"""The stop control must only end its launcher on explicit confirmation."""
from unittest.mock import Mock, patch

from scripts import offline_qwen as launcher


def test_only_explicit_confirmation_stops_services():
    for exit_code in (None, 0, 1, -1):
        assert not launcher.stop_requested(exit_code)
    assert launcher.stop_requested(42)


def test_headless_launch_does_not_open_stop_window():
    with launcher.ExitStack() as stack:
        assert launcher.start_stop_window(stack, headless=True) is None


def test_control_stops_only_the_children_of_this_launch(tmp_path):
    children = [Mock(), Mock(), Mock()]
    for process in children:
        process.poll.return_value = None
    control = Mock()
    control.poll.side_effect = [None, 42]

    def start(stack, *args):
        child = children.pop(0)
        stack.callback(child.terminate)
        return child

    java, ocr, qwen = reversed(children)
    with (patch.object(launcher, "start", side_effect=start),
          patch.object(launcher, "start_stop_window", return_value=control),
          patch.object(launcher, "check_ports"),
          patch.object(launcher, "verify_bundle", return_value={"vietdoc.gguf": "test"}),
          patch.object(launcher.webbrowser, "open"),
          patch.object(launcher.time, "sleep"),
          patch("sys.argv", ["launch", str(tmp_path)])):
        launcher.main()
    for child in (java, ocr, qwen):
        child.terminate.assert_called_once_with()
    assert control.poll.call_count == 2
