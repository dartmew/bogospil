from app.domain import combat
from app.domain.engine import AttackResult, Combatant
from app.infrastructure.models import Player


def satiety_bar(satiety: int) -> str:
    '''Шкала сытости (0–100)'''
    filled = max(0, min(10, round(satiety / 10)))
    return '■' * filled + '□' * (10 - filled)


def player_status(player: Player) -> str:
    '''Строка статуса персонажа.'''
    max_hp = combat.max_hp(player.endurance, player.trauma_count)
    return (
        f'💀  {player.trophies}\n'
        f'💚  {player.hp}/{max_hp}\n'
        f'🍖 {satiety_bar(player.satiety)}\n'
    )


def battle_status(player: Player, monster: Combatant) -> str:
    '''Статус боя: HP игрока и монстра.'''
    player_max_hp = combat.max_hp(player.endurance, player.trauma_count)
    return (
        f'⚔️ Бой против {monster.name}\n'
        f'━━━\n'
        f'Ты: 💚 {player.hp}/{player_max_hp}\n'
        f'{monster.name}: ❤️ {monster.hp}/{monster.max_hp}\n'
        f'━━━'
    )


def format_attack(result: AttackResult, attacker: str, action: str, defender: str) -> str:
    '''Форматирует результат действия в строку лога.'''
    if not result.hit:
        return f'❌ {attacker} · {action}: промах'
    text = f'{attacker} · {action} → {defender}: {result.damage} урона'
    return f'💥 КРИТ! {text}' if result.crit else text