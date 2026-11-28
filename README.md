# LB_Allods_ChatBridge

Source repository for the Windows companion app and the in-game Allods chat translation add-on.

## Build

On Windows, install Python 3 and .NET Framework 4.x developer tools. Keep the supplied wizard_ru2.png at the repository root; the release builder embeds it in the executable icon and preview artwork.

    python native/ChatBridgeReturn/build_package.py

Release outputs are written under the ignored root build/ directory. They are generated locally and are not committed.

## Offline tests

Install LuaJIT and expose it as luajit on PATH, or set LUAJIT to its executable. The tests use local mock widgets and synthetic text; they do not connect to translation services or require a running game.

    python native/ChatBridgeReturn/test_display.py
    python native/ChatBridgeReturn/test_capture.py
    python native/ChatBridgeReturn/test_return.py
    python native/ChatBridgeReturn/test_package.py

Lua fixtures validate add-on behavior, not final rendering or input hit-testing in a live game client.
