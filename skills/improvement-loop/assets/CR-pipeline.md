---
id: CR-NNN
type: pipeline              # изменение самого конвейера, а не продукта
status: proposed            # proposed | approved | rejected | applied
date: YYYY-MM-DD
target: sdlc-pipeline/skills/{{skill}}/SKILL.md
section: "{{## Раздел}}"
basis: docs/06-pipeline-metrics.md#{{метрика}} | docs/tech-debt.md (раздел «Находки»)#F-NNN
---

# CR-NNN: {{скилл}} — {{суть правки в 5 словах}}

## Основание

{{Метрика и значение против порога, либо findings с цитатой. Одно-два предложения.}}

## Было

```
{{точный текст раздела SKILL.md}}
```

## Станет

```
{{новый текст раздела}}
```

## Ожидаемый эффект

| Метрика | Сейчас | Цель | Проверяется в |
|---|---|---|---|
| {{№ и имя}} | {{…}} | {{…}} | docs/06-pipeline-metrics.md итерации N+1 |

## Решение человека

{{approved / rejected, дата, комментарий}} — `docs/approvals.md` №{{K}}.
