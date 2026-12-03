# InnK-Addons

Общие файлы организации: сборка релизов, одна на все аддоны, страница организации и плашки репозиториев.

## Как устроен репозиторий аддона

- В корне лежат папки аддонов. Имя папки совпадает с именем toc: `MyAddon/MyAddon.toc`.
- Рядом с ними лежит всё остальное: `README.md`, `CHANGELOG.md`, `LICENSE`, `.github/`, настройки линтера, тесты.
- В релиз попадают только папки аддонов.

## Как выходит релиз

Пуш в основную ветку с изменённым `<папка>/<папка>.toc` запускает сборку. Если релиза с версией из `## Version:` ещё нет, создаётся релиз `v<версия>` с двумя архивами: `<Имя>-v<версия>.zip` и `<Имя>-latest.zip`.

Чтобы выпустить новую версию, поднимите `## Version:` в toc и запушьте.

## Подключение

Файл `.github/workflows/release.yml` в репозитории аддона:

```yaml
name: Release

on:
  push:
    paths:
      - '*/*.toc'
  workflow_dispatch:

jobs:
  release:
    if: github.ref_name == github.event.repository.default_branch
    permissions:
      contents: write
    uses: InnK-Addons/.github/.github/workflows/addon-release.yml@main
```

Если папок аддонов несколько, добавьте параметры:

```yaml
    uses: InnK-Addons/.github/.github/workflows/addon-release.yml@main
    with:
      main: MyAddon
```

| Параметр | Что задаёт | По умолчанию |
|---|---|---|
| `main` | папка, из toc которой берётся версия | единственная папка с toc |
| `name` | имя архива | значение `main` |
| `folders` | папки, которые попадают в архив, через пробел | все папки верхнего уровня с toc |

## Оформление

- `profile/README.md` — страница организации на GitHub.
- `banners/<репозиторий>.gif` — плашка репозитория, 1280×256. `banners/org.gif` — плашка организации.

Плашка в README репозитория:

```html
<p align="center">
  <img src="https://raw.githubusercontent.com/InnK-Addons/.github/main/banners/<репозиторий>.gif" alt="<аддон>" width="100%">
</p>
```

Уведомление о релизе в Discord берёт плашку по тому же адресу. Нет файла — уведомление выходит без плашки.
