# Mermaid C4 — синтаксис и типичные ошибки

## Элементы

| Диаграмма | Элементы |
|---|---|
| `C4Context` | `Person(alias, "label", "descr")`, `Person_Ext`, `System(alias, "label", "descr")`, `System_Ext`, `SystemDb`, `SystemQueue`, `Enterprise_Boundary(alias, "label") { … }` |
| `C4Container` | `Container(alias, "label", "technology", "descr")`, `ContainerDb`, `ContainerQueue`, `Container_Ext`, `System_Boundary(alias, "label") { … }` |
| `C4Component` | `Component(alias, "label", "technology", "descr")`, `Container_Boundary` |
| связи | `Rel(from, to, "label", "technology")`, `BiRel`, `Rel_Back`, `Rel_U/D/L/R` для направления |

## Правила, которые ломают рендер

1. Alias — только латиница, цифры, подчёркивание. `Rel(api, бд, …)` не отрендерится.
2. Текст в кавычках не должен содержать `"`. Используй `'` или убери.
3. Фигурные скобки границ — на отдельных строках или с пробелом: `System_Boundary(b, "X") {`.
4. `title` — первая строка после типа диаграммы.
5. Технология у `Container` — третий аргумент; если его пропустить, описание попадёт в поле технологии.
6. В одном блоке — одна диаграмма. Два `C4Container` в одном блоке не рендерятся.
7. Mermaid C4 не поддерживает вложенность границ глубже 2 уровней стабильно — не вкладывай `Container_Boundary` в `System_Boundary` в `Enterprise_Boundary`.

## flowchart для потока данных

```mermaid
flowchart LR
  A[источник] -->|что передаётся| B[обработчик]
  B -->|что сохраняется| C[(хранилище)]
  B -->|событие| D[[очередь]]
```

- `[(…)]` — хранилище, `[[…]]` — очередь/подпроцесс, `[…]` — процесс.
- Каждое ребро подписано: `-->|…|`. Ребро без подписи — ошибка ворот (threat-model не знает, что защищать).
- Подпись не должна содержать `|`.

## sequenceDiagram

- `participant X as Имя` — alias латиницей.
- `->>` синхронный вызов, `-->>` ответ, `-)` асинхронное сообщение.
- Таймауты и повторы — в тексте сообщения: `A->>P: POST /payments (timeout 5s, retry 3)`.

## Быстрая проверка без рендера

- Количество `(` равно количеству `)` в каждой строке `Rel`/`Container`.
- Все alias в `Rel` объявлены выше в этом же блоке.
- Нет кириллицы вне кавычек.
