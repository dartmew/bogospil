import random

from vkbottle import GroupEventType
from vkbottle.bot import Message, MessageEvent
from vkbottle.exception_factory.base_exceptions import VKAPIError

from app.application import combat, economy, players, progression, stances
from app.application.statuses import PotionStatus, StanceStatus
from app.adapters.vkbot.art import monster_attachment
from app.adapters.vkbot.bot import bot
from app.adapters.vkbot.handlers.common import battle_kb, is_active_skill, send_turn_result
from app.adapters.vkbot.helpers import battle_status, format_attack, player_status
from app.adapters.vkbot.keyboards import (
    confirm_flee_keyboard, floor_keyboard, potions_keyboard, stance_keyboard,
)
from app.infrastructure.battle_state_repository import BattleStateRepository


def _passive_effect_log(turn: combat.BattleTurn) -> str:
    '''Строки о сработавших пассивках и горении.'''
    lines = []
    if turn.burn_damage:
        lines.append(f'🔥 Горение: −{turn.burn_damage} HP цели.')
    if turn.retaliation_damage:
        lines.append(f'↩️ Ответная тяжесть: −{turn.retaliation_damage} HP цели.')
    if turn.counter_damage:
        lines.append(f'🌀 Ответ из тени: −{turn.counter_damage} HP цели.')
    return ('\n' + '\n'.join(lines)) if lines else ''


@bot.on.message(text='Атаковать')
async def attack_handler(message: Message) -> None:
    turn = await combat.do_attack(message.from_id)

    if turn.monster is None:
        await message.answer('Бой не начат.', keyboard=floor_keyboard(turn.player))
        return

    log = format_attack(turn.player_hit, 'Ты', 'Атака', turn.monster.name)
    if turn.monster_hit is not None:
        log += '\n' + format_attack(turn.monster_hit, turn.monster.name, turn.monster_action_name, 'Ты')
    log += _passive_effect_log(turn)

    await send_turn_result(message, turn, log)


@bot.on.message(func=is_active_skill)
async def use_skill_button_handler(message: Message) -> None:
    skills = await combat.get_active_skills(message.from_id)
    skill = next(s for s in skills if s.name == message.text)
    turn = await combat.use_skill(message.from_id, skill.skill_id)

    if turn.on_cooldown:
        await message.answer(
            f'⏳ Навык «{turn.skill_name}» перезаряжается ({turn.cooldown_remaining} х.)',
            keyboard=await battle_kb(message.from_id),
        )
        return
    if turn.monster is None:
        await message.answer('Бой не начат.', keyboard=floor_keyboard(turn.player))
        return

    if skill.effects.get('ward_percent'):
        log = (
            f'🛡️ Навык «{turn.skill_name}»: земля укрывает тебя. '
            f'Получаемый урон снижен на {int(skill.effects["ward_percent"])}% '
            f'на {int(skill.effects.get("ward_turns", 1))} хода врага.'
        )
    else:
        log = format_attack(turn.player_hit, 'Ты', f'Навык «{turn.skill_name}»', turn.monster.name)
    if turn.monster_hit is not None:
        log += '\n' + format_attack(turn.monster_hit, turn.monster.name, turn.monster_action_name, 'Ты')
    log += _passive_effect_log(turn)

    await send_turn_result(message, turn, log)


async def _activate_seal(message: Message, seal_kind: str) -> None:
    turn = await combat.use_seal(message.from_id, seal_kind)
    if turn.monster is None:
        await message.answer('Бой не начат.', keyboard=floor_keyboard(turn.player))
        return
    if turn.noncombat_spent:
        await message.answer(
            'Ты уже использовал небоевое действие в этот ход. Выбери боевое действие.',
            keyboard=await battle_kb(message.from_id),
        )
        return
    if turn.seal_error:
        await message.answer(turn.seal_error, keyboard=await battle_kb(message.from_id))
        return

    if seal_kind == 'guard':
        text = '🛡 Ты активировал Печать преграды — следующая базовая атака врага будет полностью отражена.'
    else:
        text = '🔇 Ты активировал Печать безмолвия — Оковы Ци сковывают умения врага на его следующий ход.'
    text += f'\n\n{await battle_status(turn.player, turn.monster)}\n\nТеперь выбери боевое действие.'
    await message.answer(text, keyboard=await battle_kb(message.from_id))


@bot.on.message(text='Преграда')
async def guard_seal_handler(message: Message) -> None:
    await _activate_seal(message, 'guard')


@bot.on.message(text='Прерывание')
async def silence_seal_handler(message: Message) -> None:
    await _activate_seal(message, 'silence')


@bot.on.message(text='Стойка')
async def stance_menu_handler(message: Message) -> None:
    if not await progression.is_battling(message.from_id):
        player = await players.get_or_create_player(message.from_id)
        await message.answer('Стойка выбирается в бою.', keyboard=floor_keyboard(player))
        return
    if await BattleStateRepository().is_noncombat_used(message.from_id):
        await message.answer(
            'Ты уже использовал небоевое действие в этот ход. Выбери боевое действие.',
            keyboard=await battle_kb(message.from_id),
        )
        return
    available = await stances.get_available_stances(message.from_id)
    if not available:
        await message.answer('Твоё оружие не открывает ни одной стойки.', keyboard=await battle_kb(message.from_id))
        return
    lines = '\n'.join(f'• {stances.STANCES[key].name} — {stances.STANCES[key].description}' for key in available)
    await message.answer(
        f'Выбери стойку:\n{lines}\n\nСмена стойки — небоевое действие, одно за ход.',
        keyboard=stance_keyboard([(key, stances.STANCES[key].name) for key in available]),
    )


@bot.on.message(text='Зелья')
async def potions_handler(message: Message) -> None:
    if await BattleStateRepository().is_noncombat_used(message.from_id):
        await message.answer(
            'Ты уже использовал небоевое действие в этот ход. Выбери боевое действие.',
            keyboard=await battle_kb(message.from_id),
        )
        return
    potions = await economy.get_potions(message.from_id)
    if not potions:
        await message.answer('У тебя нет зелий.', keyboard=await battle_kb(message.from_id))
        return
    lines = '\n'.join(f'🧪 {p.name} ×{p.quantity}' for p in potions)
    await message.answer(f'Твои зелья:\n{lines}', keyboard=potions_keyboard(potions))


@bot.on.message(text='Побег')
async def flee_handler(message: Message) -> None:
    if await BattleStateRepository().is_noncombat_used(message.from_id):
        await message.answer(
            'Ты уже использовал небоевое действие в этот ход. Выбери боевое действие.',
            keyboard=await battle_kb(message.from_id),
        )
        return
    await message.answer('Ты уверен, что хочешь сбежать?', keyboard=confirm_flee_keyboard())


@bot.on.message(text='Подтвердить')
async def confirm_flee_handler(message: Message) -> None:
    turn = await combat.do_flee(message.from_id)

    if turn.noncombat_spent:
        await message.answer(
            'Ты уже использовал небоевое действие в этот ход. Выбери боевое действие.',
            keyboard=await battle_kb(message.from_id),
        )
        return
    if turn.monster is None and not turn.fled:
        await message.answer('Бой не начат.', keyboard=floor_keyboard(turn.player))
        return

    if turn.fled:
        status = await player_status(turn.player)
        await message.answer(f'🏃 Ты сбежал!\n\n{status}', keyboard=floor_keyboard(turn.player))
        return

    await message.answer(
        '🏃 Побег не удался! Теперь выбери боевое действие.',
        keyboard=await battle_kb(message.from_id),
    )


@bot.on.message(text='Отмена')
async def cancel_flee_handler(message: Message) -> None:
    battle = await progression.get_battle(message.from_id)
    if battle is None:
        player = await players.get_or_create_player(message.from_id)
        await message.answer('Бой не начат.', keyboard=floor_keyboard(player))
        return
    player, monster = battle
    await message.answer(await battle_status(player, monster), keyboard=await battle_kb(message.from_id))


async def _safe_edit(event: MessageEvent, text: str, keyboard, attachment: str | None = None) -> None:
    '''Редактирование сообщения; при flood control (код 9) — отправить новым сообщением.'''
    try:
        await event.edit_message(text, keyboard=keyboard, attachment=attachment)
    except VKAPIError:
        try:
            await bot.api.messages.send(
                user_id=event.user_id,
                random_id=random.getrandbits(31),
                message=text,
                keyboard=keyboard,
                attachment=attachment,
            )
        except VKAPIError:
            pass


async def _handle_potion(event: MessageEvent, vk_id: int, payload: dict) -> None:
    '''Обработка кнопки зелья в бою.'''
    r = await economy.use_potion(vk_id, payload['item_id'])
    if r.status == PotionStatus.OK:
        battle = await progression.get_battle(vk_id)
        if battle is None:
            ps = await player_status(r.player)
            text = f'🧪 Ты выпил зелье. +{r.healed} ❤️.\n\n{ps}'
            kb = floor_keyboard(r.player)
        else:
            p, m = battle
            bs = await battle_status(p, m)
            text = f'🧪 Ты выпил зелье. +{r.healed} ❤️.\n\n{bs}'
            kb = await battle_kb(vk_id)
    elif r.status == PotionStatus.ALREADY_USED:
        text = 'Ты уже использовал небоевое действие в этот ход. Выбери боевое действие.'
        kb = await battle_kb(vk_id)
    else:
        text = 'У тебя нет такого зелья.'
        kb = await battle_kb(vk_id)
    await _safe_edit(event, text, kb)


async def _handle_stance(event: MessageEvent, vk_id: int, payload: dict) -> None:
    if not await progression.is_battling(vk_id):
        player = await players.get_or_create_player(vk_id)
        await _safe_edit(event, 'Бой не начат.', floor_keyboard(player))
        return
    if await BattleStateRepository().is_noncombat_used(vk_id):
        await _safe_edit(
            event,
            'Ты уже использовал небоевое действие в этот ход. Выбери боевое действие.',
            await battle_kb(vk_id),
        )
        return
    key = payload.get('stance', '')
    status, _ = await stances.set_stance(vk_id, key)
    if status == StanceStatus.OK:
        await BattleStateRepository().mark_noncombat_used(vk_id)
        info = stances.STANCES[key]
        text = f'Ты принял стойку «{info.name}». {info.description}\n\nТеперь выбери боевое действие.'
    elif status == StanceStatus.UNCHANGED:
        text = 'Ты уже в этой стойке. Выбери боевое действие.'
    elif status == StanceStatus.UNAVAILABLE:
        text = 'Эта стойка недоступна с текущим оружием.'
    else:
        text = 'Неизвестная стойка.'
    battle = await progression.get_battle(vk_id)
    if battle is not None:
        text += f'\n\n{await battle_status(*battle)}'
    await _safe_edit(event, text, await battle_kb(vk_id))


async def _handle_back(event: MessageEvent, vk_id: int) -> None:
    '''Кнопка «назад» — вернуться к статусу боя.'''
    battle = await progression.get_battle(vk_id)
    if battle is None:
        player = await players.get_or_create_player(vk_id)
        await _safe_edit(event, 'Бой не начат.', floor_keyboard(player))
    else:
        p, m = battle
        await _safe_edit(event, await battle_status(p, m), await battle_kb(vk_id))


async def _handle_attack(event: MessageEvent, vk_id: int, payload: dict) -> None:
    '''Исход события «сражаться»: бой или попытка прокрасться.'''
    option_index = payload.get('option', 0)
    if option_index == 0:
        player, monster = await combat.start_battle_from_event(vk_id)
        await bot.api.messages.send(
            user_id=vk_id,
            random_id=random.getrandbits(31),
            message=await battle_status(player, monster),
            keyboard=await battle_kb(vk_id),
            attachment=monster_attachment(monster.is_guardian, monster.archetype_key, player.current_floor),
        )
    else:
        success, player, monster = await combat.try_sneak(vk_id)
        if success:
            ps = await player_status(player)
            await bot.api.messages.send(
                user_id=vk_id,
                random_id=random.getrandbits(31),
                message=f'Ты бесшумно прокрался мимо.\n\n{ps}',
                keyboard=floor_keyboard(player),
            )
        else:
            bs = await battle_status(player, monster)
            await bot.api.messages.send(
                user_id=vk_id,
                random_id=random.getrandbits(31),
                message=f'{monster.name} заметил тебя!\n\n{bs}',
                keyboard=await battle_kb(vk_id),
                attachment=monster_attachment(monster.is_guardian, monster.archetype_key, player.current_floor),
            )


async def _handle_resolve(event: MessageEvent, vk_id: int, payload: dict) -> None:
    '''Исход не-боевого события (не атака).'''
    result, player = await combat.resolve_and_apply(vk_id, payload['key'], payload.get('option', 0))
    if result.start_battle:
        player, monster = await combat.start_mimic_battle(vk_id)
        await _safe_edit(
            event,
            f'{result.text}\n\n{await battle_status(player, monster)}',
            await battle_kb(vk_id),
            monster_attachment(monster.is_guardian, monster.archetype_key, player.current_floor),
        )
        return
    ps = await player_status(player)
    await _safe_edit(event, f'{result.text}\n\n{ps}', floor_keyboard(player))


@bot.on.raw_event(GroupEventType.MESSAGE_EVENT, dataclass=MessageEvent)
async def event_callback_handler(event: MessageEvent) -> None:
    payload = event.payload
    vk_id = event.user_id

    if payload.get('action') == 'potion':
        await _handle_potion(event, vk_id, payload)
        return
    if payload.get('action') == 'back':
        await _handle_back(event, vk_id)
        return
    if payload.get('action') == 'stance':
        await _handle_stance(event, vk_id, payload)
        return

    if not await progression.is_event_pending(vk_id):
        return
    await progression.clear_event_pending(vk_id)

    if payload.get('key') == 'attack':
        await _handle_attack(event, vk_id, payload)
        return
    await _handle_resolve(event, vk_id, payload)
