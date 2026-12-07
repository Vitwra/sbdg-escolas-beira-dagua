# Escolas à beira d'água: SBDG

Sistema de Banco de Dados Geográficos desenvolvido como Projeto Prático da disciplina **CSI803, Banco de Dados Geográficos** (UFOP, campus João Monlevade).

**Autor:** Vitor Angelo dos Santos

## Problema

A região de João Monlevade (MG) ocupa os vales do rio Piracicaba e de seus afluentes, e a bacia registra enchentes no período chuvoso. Escolas perto de rios e córregos merecem prioridade em planos de defesa civil, mas saber quais escolas estão perto da água, e a que distância, exige cruzar a localização das escolas com a rede de drenagem.

O sistema armazena escolas, cursos d'água e setores censitários de cinco municípios (João Monlevade, Itabira, Bela Vista de Minas, Rio Piracicaba e São Gonçalo do Rio Abaixo) em um banco PostGIS e oferece, por uma interface web com mapa, consultas espaciais de proximidade, estatísticas e o cadastro de escolas.

## Arquitetura

| Camada | Tecnologia | Papel |
|---|---|---|
| SGBD | PostgreSQL 17 + PostGIS 3 | Dados e todas as operações espaciais |
| Servidor | Python 3.11, FastAPI, psycopg 3 (`app/main.py`) | API que executa SQL parametrizado e devolve GeoJSON/JSON |
| Interface | HTML, CSS, JavaScript, Leaflet (`app/static/`) | Mapa interativo no navegador |

## Funcionalidades

- Mapa com camadas de setores censitários (urbano/rural), rios e córregos, limites municipais, faixa de proximidade de 100, 250 ou 500 m e escolas coloridas pela distância ao curso d'água mais próximo.
- Filtros por município, distância máxima até a água e nome da escola.
- Ficha da escola: setor, endereço, os três cursos d'água mais próximos e as escolas a até 1 km.
- Busca por raio: clique no mapa para listar escolas e trechos de rio num raio de 0,5 a 5 km.
- Estatísticas por faixa de distância e por município.
- Cadastro, edição e exclusão de escolas clicando no mapa; o município e o setor são atribuídos pelo banco.

Objetos do banco criados para o sistema (`sql/sistema.sql`): view `vw_escola_exposicao` (KNN + `ST_Distance`), função `classe_exposicao`, gatilho `escola_localiza` (`ST_Within`) e view materializada `vw_municipio_limite`.

## Dados

| Tabela | Geometria | Registros | Fonte |
|---|---|---|---|
| `setor_censitario` | MultiPolygon | 414 | IBGE, Malha de Setores Censitários, Censo 2022 |
| `escola` | Point | 48 | © OpenStreetMap contributors (ODbL), coleta em 17/11/2026 |
| `curso_dagua` | MultiLineString | 366 | © OpenStreetMap contributors (ODbL), coleta em 17/11/2026 |
| `municipio`, `dependencia_administrativa` | (domínio) | 5 e 3 | IBGE / definição própria |

SRID: EPSG:4674 (SIRGAS 2000). A coleta, o tratamento e a documentação da base (dicionário de dados e diagrama ER) estão no repositório do exercício anterior: https://github.com/Vitwra/BDG.

## Como executar

Requisitos: PostgreSQL com PostGIS e Python 3.11.

```bash
# 1. dependências do Python
pip install -r requirements.txt

# 2. banco de dados
createdb -U postgres -E UTF8 -T template0 bdg
psql -U postgres -d bdg -v ON_ERROR_STOP=1 -f sql/schema.sql
psql -U postgres -d bdg -v ON_ERROR_STOP=1 -f sql/dados.sql
psql -U postgres -d bdg -v ON_ERROR_STOP=1 -f sql/sistema.sql

# 3. configuração: copie .env.exemplo para .env e coloque a senha do usuário postgres

# 4. iniciar o sistema
python -m uvicorn app.main:app
```

Depois, abra http://127.0.0.1:8000 no navegador.

No Windows (CMD), antes do `psql`, execute `set PGCLIENTENCODING=UTF8`.

## Estrutura

```
├── app/
│   ├── main.py            # API (FastAPI) com as consultas espaciais
│   └── static/            # interface web (index.html, app.js, style.css)
├── sql/
│   ├── schema.sql         # tabelas, restrições e índices GiST
│   ├── dados.sql          # carga dos dados
│   └── sistema.sql        # views, função e gatilho do sistema
├── scripts/
│   └── gerar_documento_tp.py   # gera o PDF de entrega
├── docs/telas/            # capturas de tela do sistema
├── requirements.txt
└── .env.exemplo
```

## Licença

Veja [`LICENSE`](LICENSE): dados do OpenStreetMap sob ODbL 1.0, dados do IBGE com citação da fonte, código sob MIT.
