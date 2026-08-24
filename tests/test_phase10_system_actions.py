from odm.gui.system_actions import command_for_action


def test_no_action_is_safe():
    assert command_for_action('none') is None
    assert command_for_action('') is None


def test_known_actions_return_commands():
    assert command_for_action('sleep')
    assert command_for_action('shutdown')
