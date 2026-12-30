import asyncio
import random

from vkbottle.bot import Message

from app.application import combat, players, progression
from app.application.statuses import ActionStatus
from app.infrastructure.battle_state_repository import BattleStateRepository
from app.adapters.vkbot.art import art_attachment
from app.adapters.vkbot.bot import bot
from app.adapters.vkbot.helpers import battle_status, player_status
from app.adapters.vkbot.keyboards import (
    battle_keyboard, death_keyboard, floor_keyboard,
)

_rest_tasks: dict[int, asyncio.Task] = {}


async def battle_kb(vk_id: int) -> str:
    '''Боевая клавиатура: активные навыки, стойка и доступная Печать.'''
    skills = await combat.get_active_skills(vk_id)
    actions = ['Стойка']
    seal = await combat.get_equipped_seal(vk_id)
    if seal and not await BattleStateRepository().is_seal_used(vk_id, seal):
        actions.append(combat.SEAL_ACTION_NAMES[seal])
    return battle_keyboard(skills, actions)


async def send_turn_result(message: Message, turn, log: str) -> None:
    '''Отправить исход хода: победа / поражение / продолжение боя.'''
    if turn.victory:
        status = await player_status(turn.player)
        loot_line = f'\n🎁 Добыча: {turn.loot_name}.' if turn.loot_name else ''
        if turn.monster.is_guardian:
            text = (
                f'{log}\n⚔️ {turn.monster.name} повержен! Путь на этаж {turn.player.max_floor} открыт!\n'
                f'+{turn.trophies} 💀, +{turn.reputation} ⭐.{loot_line}\n\n{status}'
            )
        else:
            text = (
                f'{log}\n⚔️ {turn.monster.name} повержен! '
                f'+{turn.trophies} 💀, +{turn.reputation} ⭐.{loot_line}\n\n{status}'
            )
        if turn.loot_lost:
            text += '\n⚠️ Пространственное кольцо заполнено — добыча потеряна.'
        await message.answer(text, keyboard=floor_keyboard(turn.player))
    elif turn.defeat:
        lost_line = f'Ты потерял {turn.lost_stat}.\n' if turn.lost_stat else ''
        await message.answer(f'{log}\n💀 Вы проиграли бой: {turn.monster.name}.')
        await message.answer(
            f'☠️ Ты погиб.\nСмерть оставила шрам - получена травма.\n{lost_line}Воскреснешь через 5 минут.',
            keyboard=death_keyboard(), attachment=art_attachment('death'),
        )
        asyncio.create_task(resurrect_later(message.from_id))
    else:
        status = await battle_status(turn.player, turn.monster)
        text = f'{log}\n\n{status}'
        await message.answer(text, keyboard=await battle_kb(message.from_id))


async def is_active_skill(event) -> bool:
    '''Правило: текст — имя активного навыка игрока в бою.'''
    if not await progression.is_battling(event.from_id):
        return False
    skills = await combat.get_active_skills(event.from_id)
    return any(s.name == event.text for s in skills)


async def blocked_while_dead(message: Message) -> bool:
    remaining = await progression.death_remaining(message.from_id)
    if remaining is not None:
        minutes = (remaining + 59) // 60
        await message.answer(
            f'☠️ Ты мёртв. Воскреснешь через {minutes} мин.',
            keyboard=death_keyboard(), attachment=art_attachment('death'),
        )
        return True
    revived = await progression.resurrect_player(message.from_id)
    if revived is not None:
        status = await player_status(revived)
        await message.answer(
            f'✨ Ты воскрес!\n\n{status}',
            keyboard=floor_keyboard(revived), attachment=art_attachment('resurrection'),
        )
    return False


async def blocked_while_battling(message: Message) -> bool:
    if await progression.is_battling(message.from_id):
        await message.answer('Ты в бою! Атакуй или сбеги.', keyboard=await battle_kb(message.from_id))
        return True
    return False


async def blocked_while_busy(message: Message) -> bool:
    if await progression.is_busy(message.from_id):
        player = await players.get_or_create_player(message.from_id)
        await message.answer('Действие уже выполняется…', keyboard=floor_keyboard(player))
        return True
    return False


async def blocked(message: Message) -> bool:
    '''Все блокировки разом: мёртв / в бою / занят.'''
    return (
        await blocked_while_dead(message)
        or await blocked_while_battling(message)
        or await blocked_while_busy(message)
    )


async def start_delayed_action(message: Message, satiety_cost: int = 0):
    '''Начать действие с задержкой. Возвращает (player, delay) или None, если заблокировано.'''
    result = await progression.try_start_action(message.from_id, satiety_cost=satiety_cost)
    if result.reason == ActionStatus.EVENT:
        await message.answer('Сначала разберись с текущим событием.', keyboard=floor_keyboard(result.player))
        return None
    if result.reason == ActionStatus.ACTION:
        await message.answer('Действие уже выполняется…', keyboard=floor_keyboard(result.player))
        return None
    return result.player, result.delay


async def complete_rest_after(vk_id: int, delay: int) -> None:
    '''Таймер отдыха при неполном HP: по истечении восстановить HP.'''
    player = None
    try:
        await asyncio.sleep(delay)
        player = await progression.complete_rest(vk_id)
    except asyncio.CancelledError:
        return
    finally:
        _rest_tasks.pop(vk_id, None)
    if player is not None:
        status = await player_status(player)
        await bot.api.messages.send(
            user_id=vk_id,
            random_id=random.getrandbits(31),
            message=f'Ты отдохнул у костра.\n\n{status}',
            keyboard=floor_keyboard(player),
        )


async def resurrect_later(vk_id: int, seconds: int = 300) -> None:
    await asyncio.sleep(seconds)
    player = await progression.resurrect_player(vk_id)
    if player is not None:
        status = await player_status(player)
        await bot.api.messages.send(
            user_id=vk_id,
            random_id=random.getrandbits(31),
            message=f'✨ Ты воскрес!\n\n{status}',
            keyboard=floor_keyboard(player),
            attachment=art_attachment('resurrection'),
        )
