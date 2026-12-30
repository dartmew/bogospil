from app.application.players import get_player_max_hp
from app.domain.engine import AttackResult, Combatant
from app.infrastructure.models import Player


async def player_status(player: Player) -> str:
    max_hp = await get_player_max_hp(player.vk_id)
    shown_hp = min(player.hp, max_hp)
    hp_pct = round(shown_hp / max_hp * 100) if max_hp else 0
    loc_line = f'📍 Башня · этаж {player.current_floor} (макс. {player.max_floor})'
    text = (
        f'{loc_line}\n'
        f'💀 {player.trophies} · ⭐ {player.reputation} · 🪙 {player.gold}\n'
        f'❤️ {shown_hp}/{max_hp} ({hp_pct}%) · 🍖 {player.satiety}%'
    )
    if max_hp and 0 < shown_hp / max_hp < 0.3:
        text += '\n⚠️ Стоит отдохнуть, чтобы восстановить здоровье.'
    return text


async def battle_status(player: Player, monster: Combatant) -> str:
    '''Статус боя: HP игрока и монстра.'''
    player_max_hp = await get_player_max_hp(player.vk_id)
    player_hp = min(player.hp, player_max_hp)
    return (
        f'⚔️ Бой против {monster.name}\n'
        f'━━━\n'
        f'Ты: 💚 {player_hp}/{player_max_hp}\n'
        f'{monster.name}: ❤️ {monster.hp}/{monster.max_hp}\n'
        f'━━━'
    )


def format_attack(result: AttackResult, attacker: str, action: str, defender: str) -> str:
    '''Форматирует результат действия в строку лога.'''
    if getattr(result, 'blocked', False):
        return f'🛡 Преграда полностью отразила атаку {attacker}.\n'
    if not result.hit:
        return f'❌ {attacker} · {action}: промах\n'
    text = f'{attacker} · {action} → {defender}: {result.damage} урона\n'
    return f'💥 КРИТ! {text}\n' if result.crit else text


def chapel_menu(player: Player, free_available: bool) -> str:
    '''Меню Алтаря Предков.'''
    trauma_line = f'☠️ Травм: {player.trauma_count}'
    if player.trauma_count > 0:
        trauma_line += f' (−{player.trauma_count * 5}% к макс. HP)'
    cost_line = 'Сейчас: бесплатно ✅' if free_available else 'Сейчас: 50 ⭐ (бесплатно — раз в 12 ч)'
    return (
        f'Ты у Алтаря Предков. Древний обряд снимает все травмы.\n'
        f'{trauma_line}\n'
        f'⭐ У тебя: {player.reputation}\n\n'
        f'{cost_line}'
    )
