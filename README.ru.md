# Дашборд сессий Claude Code

[English version](README.md)

Локальная веб-страница со всеми твоими сессиями Claude Code: о чём каждая, где запускалась, когда ты к ней
возвращался и что собирался делать дальше. Вместе с ней ставятся CLI `csd` и скилл, поэтому Claude может писать
в дашборд из любой сессии («запиши в комментарий дашборда…», «напомни вернуться к этой сессии в понедельник»).

![Настройки](docs/settings-ru.png)

## Что умеет

- **Таблица всех сессий** из `~/.claude/projects`: название, папка и git-ветка, даты создания и изменения, число
  запросов. Поиск по названиям, описаниям, промптам и комментариям, фильтры по папке и категории, сортировка.
- **«О чём».** Твоё описание; если его нет — однострочное AI-описание, которое `claude -p --model haiku` пишет по всей
  сессии (в фоне, около $0.005 за сессию, с твоего аккаунта Claude); если нет и его — первый запрос как черновик.
- **Переименование**, отметка **★ важная**, **архив**.
- **Категории** с цветами.
- **💬 Комментарий** к сессии: твои заметки или саммари, которые Claude дописывает через `csd comment add`.
- **⏰ Напоминания**: «вернуться к сессии такого-то числа с такой-то задачей». В этот день сессия попадает в блок
  «Сегодня» и в уведомление macOS.
- **Открыть** сессию в VS Code (расширение Claude Code), в Терминале macOS через `claude --resume` или скопировать
  эту команду.
- **Открытые сессии** отмечены, рядом их имя для сообщений из других сессий (SendMessage).
- **🗑 Удаление** файлов сессии насовсем, с подтверждением; открытую сессию удалить нельзя.
- **Русский или английский** интерфейс, переключатель в шапке.
- **Всё лишнее отключается**: AI-описания, напоминания, уведомления, комментарии, категории, удаление и отметка
  открытых сессий выключаются в ⚙ Настройках или через `csd config set`. Выключенная функция пропадает из интерфейса и CLI.

## Установка

Нужно: macOS (все функции) или Linux (без автозапуска и «Открыть в Терминале»), Python 3.8+, Claude Code.
Windows не поддерживается.

В Claude Code:

```
/plugin marketplace add AlexIvanov0704/claude-sessions-dashboard
/plugin install sessions-dashboard@claude-sessions-dashboard
```

Перезапусти Claude Code и скажи **«установи дашборд сессий»** (или `/sessions-dashboard:setup`).
Claude спросит язык, нужны ли AI-описания, как открывать сессии и нужны ли напоминания, установит всё и откроет
http://127.0.0.1:8765.

Без системы плагинов:

```bash
git clone https://github.com/AlexIvanov0704/claude-sessions-dashboard
claude-sessions-dashboard/plugins/sessions-dashboard/scripts/install.sh --lang ru
mkdir -p ~/.claude/skills && cp -r claude-sessions-dashboard/plugins/sessions-dashboard/skills/session-dashboard ~/.claude/skills/
```

## Из сессии

Говори обычными словами, скилл `session-dashboard` превратит это в вызов `csd`:

- «запиши в комментарий дашборда: фикс работает только для v2»
- «собери саммари этой сессии и положи в комментарий»
- «отметь сессию важной», «поставь категорию Исследования»
- «напомни вернуться к этой сессии 20-го, пересчитать цифры»
- «напиши сессии e707c65a» (найдёт её имя для SendMessage)

Или напрямую: `csd -h`.

## Настройки

⚙ Настройки в дашборде или CLI. Применяются сразу, кроме порта.

```bash
csd config                                  # все настройки
csd config set language en                  # ru | en
csd config set features.ai_descriptions false
csd config set ai.context "бэкенд-разработчик, платёжный сервис"   # подсказка для AI-описаний
csd config set open_with terminal           # vscode | terminal | copy
csd config set reminders.notify_hour 10
csd config set summary_style "5–8 строк, сначала вывод"            # правила для саммари от Claude
csd config set port 8800 && csd restart
```

Все ключи: `csd config keys`. Полная таблица — в [скилле установки](plugins/sessions-dashboard/skills/setup/SKILL.md).

## Где что лежит

| Путь | Что |
|------|-----|
| `~/.claude/projects/*/<id>.jsonl` | файлы сессий Claude. Только чтение, кроме кнопки 🗑 |
| `~/.claude-sessions-dashboard/meta.json` | твои названия, описания, категории, комментарии, напоминания, отметки, архив |
| `~/.claude-sessions-dashboard/summaries.json` | AI-описания |
| `~/.claude-sessions-dashboard/config.json` | настройки |
| `~/.claude-sessions-dashboard/app/` | установленная копия кода (её запускает launchd) |
| `~/Library/LaunchAgents/com.claude-sessions.*.plist` | автозапуск на macOS: сервер и ежечасная проверка напоминаний |

Сервер слушает только 127.0.0.1 и отклоняет запросы с других сайтов. С машины ничего не уходит, кроме вызовов
AI-описаний через твой собственный `claude` CLI.

## Обновление и удаление

Новая версия плагина копируется в установленное приложение при старте следующей сессии Claude (отключить:
`csd config set auto_update false`). Переустановить вручную — снова запустить `scripts/install.sh`.

Удалить: `plugins/sessions-dashboard/scripts/uninstall.sh` сохраняет данные, с `--purge` удаляет и их.
Потом `/plugin uninstall sessions-dashboard`.
