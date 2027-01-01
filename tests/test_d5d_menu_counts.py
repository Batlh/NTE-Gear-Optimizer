from types import SimpleNamespace as NS
from test_d5c_filter_transition import methods


def test_menu_computes_each_count_once_and_keeps_all_actions():
    controller = methods('inventory_menu.py', 'InventoryMenu', {'_menu'}, {})()
    calls = {'stamp': 0, 'newer': 0}
    shown = []

    def stamp():
        calls['stamp'] += 1
        return 3

    def newer():
        calls['newer'] += 1
        return 2

    def noop(*args):
        return None

    controller.store = NS(different_stamp_count=stamp, newer_count=newer)
    controller.settings = NS(popup=lambda *args: shown.append(args), menu=noop)
    controller.console = NS(enter=noop)
    controller.confirm_adopt_all = controller.export_menu = controller.import_dialog = (
        noop
    )
    controller._menu()
    assert calls == {'stamp': 1, 'newer': 1}
    title, actions = shown[0]
    assert '3 Stücke mit anderem Datenstand' in title and '2 Einträge' in title
    assert [a[0] for a in actions] == [
        'Alle auf aktuellen Datenstand übernehmen',
        'Konsole planen',
        'Module',
        'Kassetten',
        'Arks',
        'Inventar exportieren',
        'Inventar importieren',
        'Zurück',
    ]
