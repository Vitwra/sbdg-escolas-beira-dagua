"""
Gera o documento de entrega do Trabalho Prático (PDF, A4 retrato) a partir de HTML,
com as telas do sistema em docs/telas/.
Saída: saida/TP_SBDG_Escolas_Beira_Dagua.pdf
Uso:   python scripts/gerar_documento_tp.py
"""
from pathlib import Path

import pymupdf

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "saida" / "TP_SBDG_Escolas_Beira_Dagua.pdf"
REPO = "https://github.com/Vitwra/sbdg-escolas-beira-dagua"
REPO_BASE = "https://github.com/Vitwra/BDG"  # exercício anterior (coleta e documentação da base)

CSS = """
* { font-family: sans-serif; }
body { font-size: 10pt; line-height: 1.4; color: #222; }
h1 { font-size: 18pt; margin: 0 0 2pt 0; }
h2 { font-size: 12.5pt; margin: 14pt 0 4pt 0; color: #1757ac; }
p { margin: 0 0 6pt 0; text-align: justify; }
.sub { color: #555; font-size: 9.5pt; margin-bottom: 10pt; }
ul { margin: 0 0 6pt 0; }
li { margin-bottom: 2pt; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0 8pt 0; }
th, td { border: 0.5pt solid #bbb; padding: 3pt 5pt; font-size: 9pt; vertical-align: top; text-align: left; }
th { background-color: #eef3fa; }
code { font-family: monospace; font-size: 8.8pt; }
pre { font-family: monospace; font-size: 8.5pt; background-color: #f4f4f2; padding: 6pt; }
.fig { text-align: center; margin: 4pt 0 2pt 0; }
.leg { font-size: 8.8pt; color: #555; text-align: center; margin-bottom: 10pt; }
.link { font-size: 12pt; font-weight: bold; }
"""

HTML = f"""
<h1>Escolas à beira d'água</h1>
<p class="sub">Sistema de Banco de Dados Geográficos (SBDG) · CSI803 Banco de Dados Geográficos · UFOP/ICEA,
campus João Monlevade · Vitor Angelo dos Santos · dezembro de 2026</p>

<h2>1. Problema</h2>
<p>A região de João Monlevade (MG) ocupa os vales do rio Piracicaba e de seus afluentes, e a bacia registra
enchentes no período chuvoso. Escolas instaladas perto de rios e córregos merecem atenção prioritária em planos
de defesa civil, mas a pergunta "quais escolas estão perto da água, e a que distância?" não é respondida por
nenhum cadastro escolar: exige cruzar a localização das escolas com a rede de drenagem.</p>
<p>O sistema resolve esse problema: armazena escolas, cursos d'água e setores censitários de cinco municípios
(João Monlevade, Itabira, Bela Vista de Minas, Rio Piracicaba e São Gonçalo do Rio Abaixo) em um banco
PostGIS e oferece, por uma interface web com mapa, consultas espaciais de proximidade, estatísticas e
manutenção do cadastro de escolas. O público-alvo é a defesa civil e as secretarias de educação municipais.</p>

<h2>2. Dados</h2>
<table>
<tr><th>Tabela</th><th>Geometria</th><th>Registros</th><th>Fonte</th></tr>
<tr><td>setor_censitario</td><td>MultiPolygon</td><td>414</td><td>IBGE, Malha de Setores Censitários, Censo 2022</td></tr>
<tr><td>escola</td><td>Point</td><td>48</td><td>OpenStreetMap (amenity=school), coleta em 17/11/2026</td></tr>
<tr><td>curso_dagua</td><td>MultiLineString</td><td>366</td><td>OpenStreetMap (waterway=river/stream), coleta em 17/11/2026</td></tr>
<tr><td>municipio, dependencia_administrativa</td><td>(domínio)</td><td>5 e 3</td><td>IBGE / definição própria</td></tr>
</table>
<p>Todas as geometrias estão em SIRGAS 2000 (EPSG:4674). A coleta, o tratamento e a documentação da base
(dicionário de dados, diagrama ER e validações) foram feitos no exercício anterior da disciplina, no
repositório <a href="{REPO_BASE}">{REPO_BASE}</a>; este sistema reaproveita de lá os scripts
<code>sql/schema.sql</code> e <code>sql/dados.sql</code>.</p>

<h2>3. Arquitetura</h2>
<table>
<tr><th>Camada</th><th>Tecnologia</th><th>Papel</th></tr>
<tr><td>SGBD</td><td>PostgreSQL 17.4 + PostGIS 3.7.0</td><td>Armazena os dados e executa todas as operações espaciais (distância, buffer, KNN, ST_Within)</td></tr>
<tr><td>Servidor</td><td>Python 3.11, FastAPI, psycopg 3</td><td>API REST: recebe parâmetros, executa SQL parametrizado e devolve GeoJSON/JSON</td></tr>
<tr><td>Interface</td><td>HTML, CSS, JavaScript, Leaflet</td><td>Mapa interativo no navegador: camadas, filtros, popups, estatísticas e formulário de cadastro</td></tr>
</table>
<p>O usuário nunca acessa o banco diretamente: toda interação passa pela interface web, que chama a API.</p>

<h2>4. Objetos criados no banco para o sistema (<code>sql/sistema.sql</code>)</h2>
<ul>
<li><b>vw_escola_exposicao</b> (view): cada escola com o curso d'água mais próximo e a distância em metros.
Usa busca KNN pelo índice GiST (<code>ORDER BY geom &lt;-&gt; e.geom</code>) para selecionar candidatos e
<code>ST_Distance</code> sobre <code>geography</code> para a distância geodésica exata.</li>
<li><b>classe_exposicao(dist_m)</b> (função): domínio ordinal da distância (até 100 m, 100 a 250 m,
250 a 500 m, mais de 500 m).</li>
<li><b>escola_localiza</b> (gatilho BEFORE INSERT/UPDATE): ao cadastrar ou mover uma escola, o banco descobre o
setor censitário e o município por <code>ST_Within</code> e recusa pontos fora do recorte.</li>
<li><b>vw_municipio_limite</b> (view materializada com índice GiST): limites municipais obtidos por
<code>ST_Union</code> dos setores, usados para recortar camadas e calcular a rede de drenagem por município.</li>
</ul>

<h2>5. Funcionalidades e operações espaciais</h2>
<table>
<tr><th>Funcionalidade (interface)</th><th>Operação no PostGIS</th></tr>
<tr><td>Mapa com camadas de setores (urbano/rural), rios e córregos, limites municipais e escolas coloridas pela distância à água</td><td><code>ST_AsGeoJSON</code>, <code>ST_SimplifyPreserveTopology</code>, <code>ST_Intersection</code> (rios recortados pelo município)</td></tr>
<tr><td>Faixa de proximidade de 100, 250 ou 500 m em torno da hidrografia</td><td><code>ST_Buffer</code> em geography, <code>ST_Union</code>, <code>ST_Intersection</code> com a região</td></tr>
<tr><td>Filtros por município, distância máxima à água e nome</td><td>Consulta à view <code>vw_escola_exposicao</code> (KNN + <code>ST_Distance</code>)</td></tr>
<tr><td>Ficha da escola: setor, endereço, três cursos d'água mais próximos e escolas a até 1 km</td><td>KNN (<code>&lt;-&gt;</code>), <code>ST_Distance</code>, <code>ST_DWithin</code></td></tr>
<tr><td>Busca por raio: clique no mapa lista escolas e trechos de rio num raio de 0,5 a 5 km e o setor do ponto</td><td><code>ST_DWithin</code> em geography, <code>ST_Within</code></td></tr>
<tr><td>Estatísticas: totais por faixa de distância, mediana, tabela por município com extensão da rede de drenagem</td><td><code>percentile_cont</code>, <code>ST_Length</code>(<code>ST_Intersection</code>) em geography</td></tr>
<tr><td>Cadastro, edição e exclusão de escolas clicando no mapa</td><td><code>ST_MakePoint</code>, gatilho com <code>ST_Within</code>, restrições de chave estrangeira e de validade da geometria</td></tr>
</table>

<h2>6. Telas do sistema</h2>
<div class="fig"><img src="docs/telas/1_visao_geral.jpg" width="480"/></div>
<p class="leg">Figura 1. Visão geral: os cinco municípios, a rede de drenagem e as 48 escolas coloridas pela
distância ao curso d'água mais próximo. À esquerda, filtros, camadas e a lista ordenada pela distância.</p>
<div class="fig"><img src="docs/telas/2_detalhe_escola.jpg" width="480"/></div>
<p class="leg">Figura 2. Ficha de uma escola a 34 m de um córrego, com a faixa de 250 m ligada. A ficha lista os
cursos d'água mais próximos e as escolas a até 1 km, calculados no banco no momento do clique.</p>
<div class="fig"><img src="docs/telas/3_estatisticas_raio.jpg" width="480"/></div>
<p class="leg">Figura 3. Aba de estatísticas (resumo, distribuição por faixa e tabela por município) e busca por
raio de 1 km a partir de um ponto clicado no mapa.</p>
<div class="fig"><img src="docs/telas/4_cadastro.jpg" width="480"/></div>
<p class="leg">Figura 4. Cadastro de uma escola: o usuário clica no mapa e preenche os atributos; o gatilho
do banco atribui município e setor, e a ficha já mostra a distância à água.</p>

<h2>7. Resultados</h2>
<p>Das 48 escolas da base, 22 (46%) estão a até 500 m de um rio ou córrego, 12 a até 250 m e 6 a até 100 m;
a distância mediana é de 550 m. Em Rio Piracicaba, as três escolas mapeadas estão a menos de 200 m do rio.
Em João Monlevade, as escolas mais expostas se alinham ao longo dos córregos Jacuí e Viva Povo.</p>

<h2>8. Como executar</h2>
<pre>pip install -r requirements.txt
createdb -U postgres -E UTF8 -T template0 bdg
psql -U postgres -d bdg -f sql/schema.sql
psql -U postgres -d bdg -f sql/dados.sql
psql -U postgres -d bdg -f sql/sistema.sql
copy .env.exemplo .env      (e ajustar a senha do postgres)
python -m uvicorn app.main:app
abrir http://127.0.0.1:8000</pre>

<h2>9. Limitações</h2>
<p>O OpenStreetMap não é um cadastro oficial: as 48 escolas não são o total real (não há nenhuma em Bela Vista
de Minas) e 63% dos trechos de rio não têm nome. A distância é planimétrica e não considera relevo, cotas de
inundação ou canalização de córregos; a proximidade indica prioridade de análise, não risco confirmado. O
cadastro pelo sistema permite completar a base com escolas que faltam.</p>

<h2>10. Código-fonte e dados</h2>
<p>Repositório com o código-fonte do sistema (<code>app/</code>), os scripts SQL de criação e carga do banco
(<code>sql/</code>), os arquivos de configuração e as instruções de execução:</p>
<p class="link"><a href="{REPO}">{REPO}</a></p>
"""


def main():
    SAIDA.parent.mkdir(exist_ok=True)
    story = pymupdf.Story(html=HTML, user_css=CSS, archive=str(RAIZ))
    escritor = pymupdf.DocumentWriter(str(SAIDA))
    pagina = pymupdf.paper_rect("a4")
    area = pagina + (50, 50, -50, -50)
    mais = True
    while mais:
        dispositivo = escritor.begin_page(pagina)
        mais, _ = story.place(area)
        story.draw(dispositivo)
        escritor.end_page()
    escritor.close()

    # numeração de páginas
    doc = pymupdf.open(str(SAIDA))
    for i, p in enumerate(doc, 1):
        for url in (REPO, REPO_BASE):  # torna os links clicáveis
            for r in p.search_for(url):
                if url == REPO_BASE and any(r.intersects(x) for x in p.search_for(REPO)):
                    continue
                p.insert_link({"kind": pymupdf.LINK_URI, "from": r, "uri": url})
        p.insert_text((pagina.width - 90, pagina.height - 25), f"{i} / {doc.page_count}", fontsize=8, color=(0.4, 0.4, 0.4))
    doc.saveIncr()
    print("Salvo:", SAIDA, "-", doc.page_count, "páginas")


if __name__ == "__main__":
    main()
