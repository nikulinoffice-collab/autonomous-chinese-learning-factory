# Mandarin Minutes: памятка для Claude

Автоматическая фабрика 10-минутных уроков китайского для начинающих. Python-исполнитель на Render, база и файлы в Supabase, управление через Telegram-бота, публикация на YouTube. Репозиторий **публичный**.

## Как общаться
- По-русски, простыми словами, термины кратко пояснять. Владелец не программист.
- Говорить честно: что проверено, что нет, что не получилось.
- Нашёл ключ или пароль: назвать место, значение не выводить. В чате ключи не просить.

## Только после отдельного разрешения владельца
- Слияние в `main`, pull request, удаление веток.
- Любое изменение Render, Supabase (миграции, данные, функции), Telegram, YouTube. Читать можно.
- Снятие паузы, публикация, замена уже выпущенных уроков, любые траты.
- Запросы к моделям: OpenRouter даёт 50 бесплатных в сутки (сброс в 00:00 UTC), и они общие с фабрикой. Неудачные тоже считаются. Сначала назвать число запросов и не превышать его.

## Ветки
Одна рабочая ветка, новых без нужды не создавать. Готовый этап переносится в `main` целиком. Ветку `factory-state` не трогать: там зашифрованное состояние. Слияние в `main` само не обновляет Render.

## Главный принцип
Фабрика должна сама придумывать темы, слова, диалоги и грамматику. Не вписывать готовые уроки в код, а улучшать правила и проверки. Автор и рецензент всегда разные модели. Правила сценария: `docs/SCRIPT_QUALITY.md`.
- Ученик начинает с нуля: в диалогах только известные и новые слова урока.
- Каждое новое слово разбирается отдельно, рядом с полным предложением.
- Диалог похож на живой разговор, название урока звучит естественно.

## Где что лежит (`src/acl_factory/`)
- Сценарий: `draft.py` (сначала разговор, слова берутся из него), `agents.py` (вход `generate`, пиньинь `reading`), `readings.py` (чтение по словам курса и поиск сомнений), `staged.py` (шаги), `story.py` (правила диалога), `starter.py` (темы и слова), `grammar_lab.py`, `dialogue_generation.py`, `section_repair.py`, `script_review.py`, `script_qa.py`.
- Модели и лимиты: `model_routing.py`, `free_routes.py`, `lesson_budget.py`, `quota.py`. На Render лимиты задаёт база (`script_cap`).
- Урок и видео: `lesson_v2.py`, `course_engine.py`, `timing.py`, `art.py`, `motion.py`.
- Звук: `aura.py` (английский), `yunxi.py` (китайский), `tones.py`, `audio_qc.py`.
- Работа и выпуск: `autonomous.py`, `recovery.py`, `watchdog.py`, `distribution.py`.
- База и бот: `supabase/migrations`, `supabase/functions`. Проверка сценария моделями: `scripts/script_trial.py`.
- `docs/STEP*.md` это история решений. Читать только нужный файл, более новый важнее.

## Тесты
Установка: `pip install -e '.[test,studio]' numpy pypinyin==0.55.0`, нужен ffmpeg. Части запускать одновременно, `test_step15` самый долгий (около минуты):
```bash
python -m pytest -q --ignore=tests/test_step15.py > /tmp/a.log 2>&1 &
python -m pytest -q tests/test_step15.py > /tmp/b.log 2>&1 &
node --test tests/*.mjs > /tmp/c.log 2>&1 &
wait; tail -n 4 /tmp/a.log /tmp/b.log; grep -E '^# (pass|fail)' /tmp/c.log
```
SQL-тесты (`tests/run_sql.sh`) идут в GitHub Actions.

## Ловушки
- `standard.json` хранит контрольные суммы файлов, влияющих на видео. После правки любого из них обновить, иначе будет `production standard mismatch`:
```bash
python - <<'PY'
import hashlib, json
from pathlib import Path
base = Path("src/acl_factory"); f = base / "standard.json"
new = {k: hashlib.sha256((base / k).read_bytes()).hexdigest() for k in json.loads(f.read_text())}
f.write_text(json.dumps(new, indent=2) + "\n")
PY
```
- Если с прежним `standard.json` уже выпускались уроки, добавить его sha256 в список в `distribution.rebuild`. Иначе их нельзя восстановить из копии.
- `art.dot`, `art.actor`, `art.place` и палитру не менять: облик героя закреплён тестом.
- Новый файл данных добавить в `package-data` в `pyproject.toml`.
- Старым тестам без плана для начинающих нужна фикстура `ordinary`.
- Применённые миграции не править, только добавлять новые.

## Экономия токенов
Искать через `grep` и читать нужный кусок, а не файл целиком. `staged.py` очень большой. Длинный вывод писать в файл и показывать итог.
