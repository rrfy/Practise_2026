# Local Backup System

Учебный проект для летней практики: локальная система резервного копирования на Python.

## Что умеет

- инициализировать локальный репозиторий резервных копий;
- создавать снапшоты каталогов;
- хранить файлы по SHA-256 и не дублировать одинаковое содержимое;
- сжимать объекты через gzip;
- хранить метаданные снапшотов в SQLite;
- восстанавливать весь снапшот или отдельный файл;
- проверять целостность сохранённых объектов;
- показывать статистику дедупликации и сжатия;
- удалять старые снапшоты по политике `keep-last`;
- удалять неиспользуемые объекты (garbage collection);
- исключать файлы по glob-маскам;
- выполнять dry-run перед резервным копированием;
- работать без сторонних библиотек во время выполнения;
- запускать автотесты через стандартный `unittest`.

## Требования

- Python 3.10+;
- Windows, Linux или macOS.

## Быстрый запуск без установки

Проект специально сделан без обязательных сторонних зависимостей. После распаковки откройте терминал в корне проекта и выполните:

```bash
python -m backup_system --help
```

Никакой `pip install` для основного сценария не нужен. Если захотите установить консольную команду `backup-system` как пакет, это можно сделать отдельно через `python -m pip install -e .`, но для проверки проекта это необязательно.

## Самый простой сценарий проверки

1. Создайте тестовые данные:

```bash
mkdir demo_data
```

Добавьте в `demo_data` несколько текстовых файлов.

2. Инициализируйте репозиторий:

```bash
python -m backup_system --repo ./backup_repo init
```

3. Создайте первый снапшот:

```bash
python -m backup_system --repo ./backup_repo backup ./demo_data --name first
```

4. Измените один файл и создайте второй снапшот:

```bash
python -m backup_system --repo ./backup_repo backup ./demo_data --name second
```

5. Посмотрите список:

```bash
python -m backup_system --repo ./backup_repo list
```

6. Посмотрите статистику:

```bash
python -m backup_system --repo ./backup_repo stats
```

7. Проверьте целостность:

```bash
python -m backup_system --repo ./backup_repo verify
```

8. Восстановите нужный снапшот:

```bash
python -m backup_system --repo ./backup_repo restore <SNAPSHOT_ID> ./restored
```

9. Сравните `demo_data` и `restored`.

## Команды

### `init`

Создаёт структуру репозитория и SQLite-базу.

```bash
python -m backup_system --repo ./backup_repo init
```

### `backup`

Создаёт снапшот.

```bash
python -m backup_system --repo ./backup_repo backup ./data --name daily
```

Исключения можно задавать несколько раз:

```bash
python -m backup_system --repo ./backup_repo backup ./data \
  --exclude "*.tmp" \
  --exclude "__pycache__/*" \
  --exclude ".git/*"
```

Предварительный просмотр без записи:

```bash
python -m backup_system --repo ./backup_repo backup ./data --dry-run
```

### `list`

```bash
python -m backup_system --repo ./backup_repo list
```

### `show`

```bash
python -m backup_system --repo ./backup_repo show <SNAPSHOT_ID>
```

### `restore`

Полное восстановление:

```bash
python -m backup_system --repo ./backup_repo restore <SNAPSHOT_ID> ./restore_dir
```

Один файл:

```bash
python -m backup_system --repo ./backup_repo restore <SNAPSHOT_ID> ./restore_dir --path notes/report.txt
```

### `verify`

Проверить все используемые объекты:

```bash
python -m backup_system --repo ./backup_repo verify
```

Только один снапшот:

```bash
python -m backup_system --repo ./backup_repo verify <SNAPSHOT_ID>
```

### `prune`

Оставить только последние 3 снапшота:

```bash
python -m backup_system --repo ./backup_repo prune --keep-last 3
```

Добавьте `--dry-run`, чтобы сначала увидеть, что будет удалено.

### `stats`

```bash
python -m backup_system --repo ./backup_repo stats
```

## Автотесты

```bash
python -m unittest discover -s tests -v
```

Тесты создают временные каталоги и не затрагивают пользовательские файлы.

## Архитектура

Подробное описание находится в `docs/architecture.md`.

Кратко:

```text
source directory
      |
      v
 file scanner -> SHA-256 -> object storage (gzip)
      |                         |
      +------ metadata --------+
                  |
                  v
              SQLite DB
                  |
        list / verify / restore
```

## Почему это инкрементальное резервное копирование

Каждый снапшот содержит полное логическое состояние каталога, но физически новый объект создаётся только тогда, когда в репозитории ещё нет файла с таким SHA-256. Если файл не изменился между двумя снапшотами, его содержимое повторно не записывается.

Это упрощённая модель content-addressed storage, похожая по идее на подходы, используемые в системах контроля версий и современных backup-решениях.

## Ограничения учебной версии

- нет шифрования;
- нет удалённого S3/FTP-хранилища;
- нет VSS/снапшотов файловой системы для файлов, изменяемых прямо во время чтения;
- символьные ссылки пропускаются;
- права доступа восстанавливаются в пределах возможностей текущей ОС;
- метаданные ACL/xattrs не сохраняются.

Эти пункты удобно указать в отчёте как направления дальнейшего развития.

## Запуск одной командой

Для Windows можно запустить:

```bat
run_demo.bat
```

Для Linux/macOS:

```bash
./run_demo.sh
```

Скрипт создаст виртуальное окружение, установит проект в editable-режиме, запустит демонстрацию и затем автотесты.

Для отчёта можно использовать файл `REPORT.md`, а для дневника практики — `PRACTICE_PLAN.md`.
