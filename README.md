# Claude Companion (Windows & macOS)

Автономная утилита, которая запускает **Claude Desktop** и **Claude Code** строго внутри изолированного туннеля (`vless://` Xray Reality / XHTTP / Vision или HTTP/SOCKS5), не затрагивая остальной интернет, игры и программы на компьютере.

Готовые сборки под **Windows 10/11** и **macOS (Apple Silicon M1–M4 и Intel)** лежат во вкладке **[Releases](../../releases)** справа!

---

## Скачать готовую программу

Перейдите в раздел **[Releases](../../releases/latest)** и скачайте файл под свою ОС:
- **Windows x64:** `ClaudeCompanion-Windows-x64.exe`
- **macOS (M1 / M2 / M3 / M4):** `ClaudeCompanion-macOS-AppleSilicon-arm64.dmg`
- **macOS (Intel):** `ClaudeCompanion-macOS-Intel-x64.dmg`

> На **macOS** после копирования `ClaudeCompanion.app` в `/Applications` один раз снимите карантин загрузки в Терминале:
> ```bash
> xattr -cr /Applications/ClaudeCompanion.app
> ```

---

## Архитектура репозитория (удобно для вайбкодинга и доработок)

Код Windows и macOS **не смешан в спагетти** — каждая платформа лежит в своей собственной чистой папке с отдельными небольшими модулями:

```text
claude-companion/
├── windows/                        # Полный автономный проект под Windows 10/11
│   ├── main.py                     # Точка входа (pywebview EdgeChromium + Single-Instance Mutex)
│   ├── build_win.ps1               # Локальная сборка .exe в 1 команду (сама качает xray.exe)
│   ├── ClaudeCompanion.spec        # Конфиг упаковки PyInstaller --onefile
│   ├── ui/                         # Интерфейс Антропика, анимации, баблы и журнал событий
│   └── src/claude_companion/
│       ├── bridge.py               # Связка UI <-> Python и фоновый монитор сна/процессов
│       ├── tray.py / tray_popup.py # Нативный Win32 трей и кастомное тёмное меню
│       └── core/
│           ├── vless_client.py     # Клиент Xray-core (VLESS Reality / XHTTP / Vision)
│           ├── proxy_server.py     # Локальный асинхронный HTTP/SOCKS5 форвардер
│           ├── firewall.py         # Щит Windows Firewall (AppContainer + Exe + Claude Code) и hosts
│           ├── process_guard.py    # Win32 Toolhelp перехват запуска Claude без прокси
│           ├── claude_code_guard.py# Разделение путей Claude Desktop и Claude Code CLI
│           ├── installer.py        # Проверка версий и установка офлайн MSIX через туннель
│           ├── launcher.py         # Запуск с принудительным --proxy-server и env прокси
│           ├── browser.py          # Изолированный Chrome/Edge без утечек DNS и WebRTC
│           ├── auth_guard.py       # Перехват ссылок входа из буфера обмена
│           ├── cleaner.py          # Очистка Device ID и кэшей с сохранением MCP
│           └── notifier.py         # Центр уведомлений и приоритетных баблов
│
├── macos/                          # Полный автономный проект под macOS (arm64 & Intel)
│   ├── main.py                     # Точка входа (pywebview WebKit/Cocoa + flock)
│   ├── build_mac.command           # Локальная сборка .app + .dmg двойным кликом на Mac
│   ├── ClaudeCompanionMac.spec     # Конфиг упаковки macOS .app BUNDLE
│   ├── ui/                         # Интерфейс Антропика
│   └── src/claude_companion/
│       ├── bridge.py               # Связка UI <-> Python под macOS
│       ├── tray.py                 # Нативная иконка в верхнем Menu Bar (Cocoa NSStatusBar)
│       └── core/                   # Нативные macOS-модули (pfctl + /etc/hosts, DMG hdiutil, POSIX ps, pbpaste)
│
├── RELEASE_NOTES.md                # Описание и памятка, публикуемые автоматически в GitHub Releases
└── .github/workflows/              # Облачная автосборка Windows (.exe) + macOS (.dmg/.zip) -> Releases
```

### Как собрать самому локально после правок

- **На Windows (PowerShell):**
  ```powershell
  cd windows
  .\build_win.ps1
  ```
  Готовый файл появится в `windows\dist\ClaudeCompanion-Windows-x64.exe`.

- **На macOS (Терминал или двойной клик по `build_mac.command`):**
  ```bash
  cd macos
  ./build_mac.command
  ```
  Готовые `ClaudeCompanion.app` и `.dmg` появятся в `macos/dist/`.

- **Через GitHub Actions (авто-релиз сразу под обе ОС):**
  Создайте новый тег версии (например, `git tag v2.0.1 && git push origin v2.0.1`) или запустите workflow **Build & Release (Windows + macOS)** вручную во вкладке **Actions** с галочкой публикации релиза.
