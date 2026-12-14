# crud-login

Autenticação e cadastro de usuários em Flask, base de estudo de arquitetura web segura.

## Estrutura

- `app.py` — aplicação Flask
- `auth.py` — autenticação
- `database.py` — acesso a dados
- `templates/` e `static/` — interface web
- `.env.example` — variáveis de ambiente esperadas, sem segredos

## Como executar

```bash
pip install -r requirements.txt
cp .env.example .env
python app.py
```

## Licença

MIT. Veja [LICENSE](LICENSE).
