"""Central per-field sign table. OPEN is a documented pending game check."""

NUMERIC_FIELDS = (
    'ScaleDirect',
    'ScalingPercentPP',
    'UniversalPP',
    'ElementPP',
    'SkillPP',
    'OtherPP',
    'ReductionPP',
    'CritRatePP',
    'CritDamagePP',
    'Break',
    'ExtraBreakBuff',
    'CycleIntensity',
    'HealingPP',
    'ShieldPP',
)
SIGN_DOMAINS = {
    (group, field): {
        'negative': 'NO' if group in ('x', 'y') or field == 'ScaleDirect' else 'OPEN',
        'source': (
            'Auftrag 2A-7 Revision 1, Schritt 1b M01: Teilwerte nicht negativ'
            if group in ('x', 'y')
            else 'CORE_CONTRACTS.md; comparison/factors.py:scale nonnegative=True'
            if field == 'ScaleDirect'
            else 'Nutzerprüfung im Spiel ausstehend; Review-Entscheidung 2026-11-29'
        ),
    }
    for group in ('current', 'x', 'y')
    for field in NUMERIC_FIELDS
    if group != 'current' or field != 'ScalingPercentPP'
}
SIGN_DOMAINS[('white', 'WhitePanelBase')] = {
    'negative': 'NO',
    'source': 'comparison/swap.py:compile_swap WhitePanelBase nonnegative=True',
}
SIGN_DOMAINS[('level', 'ArkLevel')] = {
    'negative': 'NO',
    'source': 'Ark-Level Ganzzahl 1 bis 80, Auftrag 2A-3/2A-7',
}


def negative_policy(group, field):
    return SIGN_DOMAINS.get((group, field), {'negative': 'OPEN'})['negative']
