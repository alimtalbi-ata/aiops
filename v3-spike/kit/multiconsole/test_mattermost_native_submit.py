"""The existing editor is typed into, and only its exact Send Now can be used."""
from pathlib import Path
from runpy import run_path
import unittest
from unittest.mock import Mock,call

prepare=run_path(str(Path(__file__).with_name("mattermost-capture.py")))["prepare_native_submission"]


class NativeSubmitTest(unittest.TestCase):
    def test_native_entry_and_button(self):
        page,box=Mock(),Mock()
        button=page.locator.return_value
        button.count.return_value=1
        button.is_enabled.return_value=True
        self.assertIs(prepare(page,box),button)
        self.assertEqual(box.method_calls,[call.click(),call.press("Control+a"),call.press("Backspace"),
                                          call.press_sequentially("/aiops incident",delay=35)])
        self.assertEqual(page.wait_for_function.call_args.kwargs["arg"],"/aiops incident")
        self.assertIn("aria-disabled",page.wait_for_function.call_args.args[0])
        page.locator.assert_called_once_with('#post-create [data-testid="SendMessageButton"]')
        button.click.assert_not_called()

    def test_ambiguous_or_disabled_is_never_clicked(self):
        for count,enabled in ((0,False),(1,False),(2,True)):
            page,box=Mock(),Mock()
            button=page.locator.return_value
            button.count.return_value=count
            button.is_enabled.return_value=enabled
            with self.assertRaises(RuntimeError):
                prepare(page,box)
            button.click.assert_not_called()
