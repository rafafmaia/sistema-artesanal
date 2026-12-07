# Sistema Artesanal — Apoio à Precificação de Produtos Artesanais

Aplicação **Django** (templates + CSS/JS simples, sem TypeScript, sem DRF, sem frontend separado) para cadastrar materiais e produtos, calcular o preço sugerido mostrando a composição, e consultar um histórico imutável com o detalhe por material.

## Estrutura de pastas

```
manage.py
requirements.txt
setup/                      # configuração do projeto (settings, urls, wsgi)
core/                       # parte compartilhada: autenticação e interface
├── static/assets/
│   ├── css/app.css         # CSS puro
│   ├── js/                 # JavaScript simples (pricing_form.js, product_form.js)
│   └── img/                # marca.svg (favicon)
├── templates/
│   ├── base.html
│   ├── partials/
│   │   ├── sidebar/        # sidebar.html, bottom_nav.html, mobile_note.html
│   │   ├── page_header.html, messages.html, form_errors.html
│   └── registration/       # login.html, signup.html
├── templatetags/formatacao.py   # filtros brl, number_br, percent_br
└── forms.py, views.py, urls.py  # cadastro/login/logout
precificacao/               # domínio: materiais, produtos, cálculo e histórico
├── models.py, forms.py, views.py, urls.py, admin.py
├── servicos.py             # fórmula (função pura, sem banco)
├── templates/precificacao/ # telas T1–T7
├── management/commands/seed_demo.py
├── migrations/
└── tests/
```

## Como rodar

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo          # usuário demo / senha artesanal123
python manage.py runserver 0.0.0.0:8000
python manage.py test               # 19 testes
```

Banco: SQLite por padrão; se `DATABASE_URL` existir, é usado (ex.: PostgreSQL). `SECRET_KEY` e `DEBUG` vêm de variáveis de ambiente. Troque a senha da conta demo antes de qualquer uso público.

## Histórico com tabela auxiliar

- **`Precificacao`** guarda os totais e os parâmetros do cálculo (tempo, valor da hora, margem, comissão) — registro imutável.
- **`ItemPrecificacao`** (tabela auxiliar, `Precificacao 1—N ItemPrecificacao`) guarda **um item por material** usado: nome, unidade, quantidade, custo unitário e subtotal, copiados no dia do cálculo. A FK para `Material` é opcional (`SET_NULL`): se o material for editado ou excluído, o histórico não muda. A soma dos subtotais é igual ao `custo_material`.
- Ao clicar em **Calcular** nada é gravado; os itens ficam na sessão e aparecem em "Materiais deste cálculo". Ao **Salvar no histórico**, a precificação e seus itens são criados na mesma transação; reenviar o mesmo cálculo não duplica nada.
- A tela de **Detalhe (T6)** mostra a tabela "Materiais usados naquele dia". Registros anteriores à tabela auxiliar mostram só o total de matéria-prima.
- No Django Admin, itens aparecem somente leitura dentro da precificação.

## Telas

T1 Materiais · T2 Produtos · T3 Ficha do produto · T4 Precificar · T5 Histórico · T6 Detalhe da precificação · T7 Configurações.

## Regras principais

- Preço = Custo unitário ÷ (1 − margem − comissão/imposto), com margem e comissão sobre o **preço de venda**; custo unitário = matéria-prima + mão de obra + custo indireto por peça.
- Margem + comissão/imposto ≥ 100 % bloqueia o cálculo. Valores em `Decimal`.
- Cada usuária só vê os próprios dados (acesso a registros alheios retorna 404).
- Material usado em algum produto não pode ser excluído; excluir um produto preserva o histórico (`produto_nome` + `SET_NULL`).

## Fora do escopo

Vendas, lotes, marketplaces, PDF, gráficos, fotos, API REST, app nativo e o algoritmo KMP (trabalho separado).
