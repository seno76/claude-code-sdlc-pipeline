# SRS — пример (все операции описаны)

| ID | Требование | Приоритет | Endpoint |
|---|---|---|---|
| FR-001 | Пользователь входит по email и паролю | Must | POST /api/v1/auth/login |
| FR-002 | Пользователь открывает счёт по ID | Must | GET /api/v1/invoices/{id} |
| FR-003 | Администратор удаляет счёт (deleteInvoice) | Should | — |
| NFR-005 | Сервис отдаёт проверку живости на /healthz | Must | — |
