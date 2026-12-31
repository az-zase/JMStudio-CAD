# Как помочь проекту / Contributing

## Русский

**Ошибка.** Проверьте, что у вас последняя версия. Запустите самодиагностику: вкладка Jewelmaker → «Настройки» → «Самодиагностика». Создайте обращение в Issues, приложите отчёт `selftest_report.txt` и опишите, что нажимали. Снимок экрана помогает. Если Blender закрылся сам, приложите файл `.crash.txt`: на Windows он лежит в папке `%TEMP%`.

**Идея.** Напишите, какое изделие или шаг работы вам нужен и как вы делаете это сейчас. Размеры и фото настоящего изделия полезнее общего описания.

**Код.** Ядро в папках `core`, `generators`, `gems` не зависит от Blender и проверяется автотестами (`cd tests`, `python -m unittest`). Внешние пакеты не добавляем: только Blender и его numpy.

**Перевод.** Надписи в коде русские, английские лежат в `jewelmaker_studio/locale/en.json`. Поправить перевод можно прямо там. Новый язык: скопируйте файл под новым кодом и добавьте строку в `LANGUAGES` в `core/i18n.py`. Фигурные скобки `{}` в переводе должны остаться все.

## English

**Bugs.** Check that you have the latest version. Run the self-test: Jewelmaker tab → “Settings” → “Self-test”. Open an issue, attach `selftest_report.txt` and describe what you clicked. A screenshot helps. If Blender closed by itself, attach the `.crash.txt` file: on Windows it is in `%TEMP%`.

**Ideas.** Tell us which piece or step of work you need and how you do it now. Dimensions and a photo of a real piece are more useful than a general description.

**Code.** The core in `core`, `generators` and `gems` does not depend on Blender and is covered by automated tests (`cd tests`, `python -m unittest`). We add no external packages: only Blender and its numpy.

**Translation.** Strings in the code are Russian; the English ones are in `jewelmaker_studio/locale/en.json`, and you can correct them there. For a new language, copy the file under a new code and add a line to `LANGUAGES` in `core/i18n.py`. Keep every `{}` in the translation.
