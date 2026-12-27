# Troubleshooting

## Cursor or Shortcuts Don't Respond
1. Open **System Settings → Privacy & Security → Accessibility**.
2. Ensure your terminal app (e.g., Terminal, iTerm2, Ghostty, VS Code) or `desktop-controller` is enabled.
3. Click **Grant Access…** in **Settings → Controller** if Accessibility shows *Not Granted*.

## Controller Connects Over Bluetooth but No Input Appears
- Press any face button or reconnect the controller via **System Settings → Bluetooth**.
- Run `uv run desktop-controller --debug` to inspect live HID `0x30` reports and verify buttons/sticks are streaming.

## Gyroscope Cursor Drifts
- Keep the controller still on a flat surface for ~1 second at startup for automatic zero-bias calibration.
- Press **`L3 + R3`** (or click **Recalibrate Gyro** in **Settings → Controller**) anytime to re-zero the gyroscope.

## Voice Dictation Shortcut Doesn't Trigger
- Desktop Controller reads macOS's `CustomizedDictationHotKey` preference automatically.
- Verify **System Settings → Keyboard → Dictation** is enabled and has a shortcut assigned.
