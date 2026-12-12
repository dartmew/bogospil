import random

from vkbottle import GroupEventType
from vkbottle.bot import Message, MessageEvent

from app.application import combat, economy, players, progression
from app.application.statuses import PotionStatus
from app.adapters.vkbot.bot import bot
from app.adapters.vkbot.handlers.common import battle_kb
from app.adapters.vkbot.helpers import battle_status, player_status
from app.adapters.vkbot.keyboards import floor_keyboard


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
        text = 'Ты уже пил зелье в этот ход.'
        kb = await battle_kb(vk_id)
    else:
        text = 'У тебя нет такого зелья.'
        kb = await battle_kb(vk_id)
    await event.edit_message(text, keyboard=kb)


async def _handle_back(event: MessageEvent, vk_id: int) -> None:
    '''Кнопка «назад» — вернуться к статусу боя.'''
    battle = await progression.get_battle(vk_id)
    if battle is None:
        player = await players.get_or_create_player(vk_id)
        await event.edit_message('Бой не начат.', keyboard=floor_keyboard(player))
    else:
        p, m = battle
        await event.edit_message(await battle_status(p, m), keyboard=await battle_kb(vk_id))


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
            )


async def _handle_resolve(event: MessageEvent, vk_id: int, payload: dict) -> None:
    '''Исход не-боевого события (не атака).'''
    result, player = await combat.resolve_and_apply(vk_id, payload['key'], payload.get('option', 0))
    ps = await player_status(player)
    await event.edit_message(f'{result.text}\n\n{ps}', keyboard=floor_keyboard(player))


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

    if not await progression.is_event_pending(vk_id):
        return
    await progression.clear_event_pending(vk_id)

    if payload.get('key') == 'attack':
        await _handle_attack(event, vk_id, payload)
        return
    await _handle_resolve(event, vk_id, payload)