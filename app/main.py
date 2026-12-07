"""
SBDG "Escolas à beira d'água" - backend (FastAPI + PostgreSQL/PostGIS).

Todas as operações espaciais (distâncias, buffers, KNN, ST_Within) são feitas
no banco; a API apenas recebe os parâmetros e devolve GeoJSON/JSON para a
interface web em app/static.

Uso:  python -m uvicorn app.main:app --reload    (a partir da pasta do projeto)
      depois abra http://127.0.0.1:8000
"""
import json
import os
from pathlib import Path
from typing import Optional

import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")
DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise SystemExit("Defina DATABASE_URL no arquivo .env (veja .env.exemplo).")

app = FastAPI(title="Escolas à beira d'água", version="1.0")
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


def conectar():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def consultar(sql: str, params=None):
    with conectar() as c:
        return c.execute(sql, params or {}).fetchall()


def feature_collection(linhas, campo_geom="geojson"):
    feats = []
    for r in linhas:
        geom = json.loads(r.pop(campo_geom))
        props = {k: (float(v) if hasattr(v, "is_finite") else v) for k, v in r.items()}  # Decimal -> float
        props = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in props.items()}
        feats.append({"type": "Feature", "geometry": geom, "properties": props})
    return {"type": "FeatureCollection", "features": feats}


def erro_banco(e: Exception):
    msg = getattr(getattr(e, "diag", None), "message_primary", None) or str(e)
    raise HTTPException(status_code=400, detail=msg)


# ------------------------------------------------------------------ páginas
@app.get("/", include_in_schema=False)
def pagina():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


# ------------------------------------------------------------------ domínios
@app.get("/api/municipios")
def municipios():
    return consultar("""
        SELECT m.cod_ibge, m.nome,
               ST_XMin(b) AS oeste, ST_YMin(b) AS sul, ST_XMax(b) AS leste, ST_YMax(b) AS norte
        FROM municipio m
        JOIN (SELECT cd_mun, ST_Extent(geom)::geometry AS b FROM setor_censitario GROUP BY cd_mun) e
          ON e.cd_mun = m.cod_ibge
        ORDER BY m.nome""")


@app.get("/api/dependencias")
def dependencias():
    return consultar("SELECT codigo, descricao FROM dependencia_administrativa ORDER BY codigo")


# ------------------------------------------------------------------ camadas
@app.get("/api/camadas/municipios")
def camada_municipios():
    return feature_collection(consultar("""
        SELECT cod_ibge, nome, ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 0.0002), 5) AS geojson
        FROM vw_municipio_limite"""))


@app.get("/api/camadas/setores")
def camada_setores(mun: Optional[int] = None):
    return feature_collection(consultar("""
        SELECT s.cd_setor, s.situacao, s.cd_sit, s.cd_tipo, s.area_km2, s.nm_dist AS distrito,
               m.nome AS municipio,
               (SELECT count(*) FROM escola e WHERE e.cd_setor = s.cd_setor) AS n_escolas,
               ST_AsGeoJSON(ST_SimplifyPreserveTopology(s.geom, 0.00003), 5) AS geojson
        FROM setor_censitario s JOIN municipio m ON m.cod_ibge = s.cd_mun
        WHERE %(mun)s::int IS NULL OR s.cd_mun = %(mun)s""", {"mun": mun}))


@app.get("/api/camadas/rios")
def camada_rios(mun: Optional[int] = None):
    return feature_collection(consultar("""
        WITH area AS (SELECT ST_Union(geom) AS g FROM vw_municipio_limite
                      WHERE %(mun)s::int IS NULL OR cod_ibge = %(mun)s)
        SELECT c.id_trecho, COALESCE(c.nome, 'Curso d''água sem nome') AS nome, c.tipo, c.extensao_km,
               ST_AsGeoJSON(ST_Intersection(c.geom, a.g), 5) AS geojson   -- recorta pelo limite
        FROM curso_dagua c, area a
        WHERE ST_Intersects(c.geom, a.g)""", {"mun": mun}))


@app.get("/api/camadas/faixa")
def camada_faixa(d: int = Query(500, ge=10, le=2000), mun: Optional[int] = None):
    """Faixa de d metros em torno dos cursos d'água (buffer em geography), recortada pela região."""
    return feature_collection(consultar("""
        WITH area AS (
          SELECT ST_Union(geom) AS g FROM vw_municipio_limite
          WHERE %(mun)s::int IS NULL OR cod_ibge = %(mun)s
        ), faixa AS (
          SELECT ST_Union(ST_Buffer(c.geom::geography, %(d)s)::geometry) AS g
          FROM curso_dagua c, area a
          WHERE ST_DWithin(c.geom::geography, a.g::geography, %(d)s)
        )
        SELECT %(d)s AS distancia_m,
               ST_AsGeoJSON(ST_SimplifyPreserveTopology(ST_Intersection(f.g, a.g), 0.0001), 5) AS geojson
        FROM faixa f, area a""", {"d": d, "mun": mun}))


# ------------------------------------------------------------------ escolas
@app.get("/api/escolas")
def escolas(mun: Optional[int] = None, dist_max: Optional[int] = Query(None, ge=0, le=5000),
            busca: Optional[str] = None):
    return feature_collection(consultar("""
        SELECT id_escola, nome, cod_inep, logradouro, bairro, municipio, cod_ibge, cd_setor, situacao,
               distrito, dependencia, rio_nome, rio_tipo, dist_m, classe, osm_id,
               ST_AsGeoJSON(geom, 6) AS geojson
        FROM vw_escola_exposicao
        WHERE (%(mun)s::int IS NULL OR cod_ibge = %(mun)s)
          AND (%(dmax)s::int IS NULL OR dist_m <= %(dmax)s)
          AND (%(busca)s::text IS NULL OR nome ILIKE '%%' || %(busca)s || '%%')
        ORDER BY dist_m""", {"mun": mun, "dmax": dist_max, "busca": busca or None}))


@app.get("/api/escolas/{id_escola}")
def escola_detalhe(id_escola: int):
    linhas = consultar("""
        SELECT id_escola, nome, cod_inep, logradouro, bairro, municipio, cod_ibge, cd_setor, situacao,
               distrito, dependencia, dt_coleta, osm_id, rio_nome, dist_m, classe,
               ST_Y(geom) AS lat, ST_X(geom) AS lon
        FROM vw_escola_exposicao WHERE id_escola = %(id)s""", {"id": id_escola})
    if not linhas:
        raise HTTPException(404, "Escola não encontrada")
    esc = linhas[0]
    # os 3 cursos d'água mais próximos (KNN + distância geodésica)
    esc["rios_proximos"] = consultar("""
        SELECT COALESCE(c.nome, 'Sem nome (trecho ' || min(c.id_trecho) || ')') AS nome, min(c.tipo) AS tipo,
               round(min(ST_Distance(e.geom::geography, c.geom::geography))::numeric) AS dist_m
        FROM escola e
        CROSS JOIN LATERAL (SELECT * FROM curso_dagua ORDER BY geom <-> e.geom LIMIT 20) c
        WHERE e.id_escola = %(id)s
        GROUP BY c.nome, CASE WHEN c.nome IS NULL THEN c.id_trecho END  -- trechos do mesmo rio contam uma vez
        ORDER BY 3 LIMIT 3""", {"id": id_escola})
    # outras escolas a até 1 km
    esc["vizinhas"] = consultar("""
        SELECT v.nome, round(ST_Distance(e.geom::geography, v.geom::geography)::numeric) AS dist_m
        FROM escola e JOIN escola v
          ON v.id_escola <> e.id_escola AND ST_DWithin(e.geom::geography, v.geom::geography, 1000)
        WHERE e.id_escola = %(id)s ORDER BY 2""", {"id": id_escola})
    return esc


class EscolaEntrada(BaseModel):
    nome: str = Field(min_length=2, max_length=200)
    cod_inep: Optional[str] = Field(None, max_length=20)
    logradouro: Optional[str] = Field(None, max_length=200)
    bairro: Optional[str] = Field(None, max_length=150)
    dependencia: str = "NAO_INFORMADA"
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


def _limpa(v):
    return v.strip() or None if isinstance(v, str) else v


@app.post("/api/escolas", status_code=201)
def escola_criar(e: EscolaEntrada):
    try:
        with conectar() as c:
            r = c.execute("""
                INSERT INTO escola (nome, cod_inep, logradouro, bairro, dependencia, geom)
                VALUES (%(nome)s, %(cod_inep)s, %(logradouro)s, %(bairro)s, %(dependencia)s,
                        ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4674))
                RETURNING id_escola""", {**{k: _limpa(v) for k, v in e.model_dump().items()}}).fetchone()
    except psycopg.Error as err:
        erro_banco(err)
    return escola_detalhe(r["id_escola"])  # depois do commit, para a nova conexão enxergar a escola


@app.put("/api/escolas/{id_escola}")
def escola_editar(id_escola: int, e: EscolaEntrada):
    try:
        with conectar() as c:
            r = c.execute("""
                UPDATE escola SET nome = %(nome)s, cod_inep = %(cod_inep)s, logradouro = %(logradouro)s,
                       bairro = %(bairro)s, dependencia = %(dependencia)s,
                       geom = ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4674)
                WHERE id_escola = %(id)s RETURNING id_escola""",
                          {**{k: _limpa(v) for k, v in e.model_dump().items()}, "id": id_escola}).fetchone()
    except psycopg.Error as err:
        erro_banco(err)
    if not r:
        raise HTTPException(404, "Escola não encontrada")
    return escola_detalhe(id_escola)


@app.delete("/api/escolas/{id_escola}")
def escola_excluir(id_escola: int):
    with conectar() as c:
        r = c.execute("DELETE FROM escola WHERE id_escola = %(id)s RETURNING nome", {"id": id_escola}).fetchone()
    if not r:
        raise HTTPException(404, "Escola não encontrada")
    return {"excluida": r["nome"]}


# ------------------------------------------------------------------ análises
@app.get("/api/raio")
def busca_raio(lat: float, lon: float, r: int = Query(1000, ge=50, le=10000)):
    """Escolas e cursos d'água num raio de r metros de um ponto clicado no mapa."""
    p = {"lat": lat, "lon": lon, "r": r}
    pt = "ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4674)::geography"
    esc = consultar(f"""
        SELECT id_escola, nome, municipio, dist_m AS dist_agua_m, classe,
               round(ST_Distance(geom::geography, {pt})::numeric) AS dist_ponto_m
        FROM vw_escola_exposicao
        WHERE ST_DWithin(geom::geography, {pt}, %(r)s) ORDER BY dist_ponto_m""", p)
    rios = consultar(f"""
        SELECT COALESCE(nome, 'Curso d''água sem nome') AS nome, tipo,
               round(ST_Distance(geom::geography, {pt})::numeric) AS dist_ponto_m
        FROM curso_dagua WHERE ST_DWithin(geom::geography, {pt}, %(r)s) ORDER BY 3 LIMIT 10""", p)
    setor = consultar("""
        SELECT s.cd_setor, s.situacao, m.nome AS municipio FROM setor_censitario s
        JOIN municipio m ON m.cod_ibge = s.cd_mun
        WHERE ST_Within(ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4674), s.geom)""", p)
    return {"escolas": esc, "rios": rios, "setor": setor[0] if setor else None}


@app.get("/api/estatisticas")
def estatisticas(mun: Optional[int] = None):
    p = {"mun": mun}
    filtro = "WHERE %(mun)s::int IS NULL OR cod_ibge = %(mun)s"
    resumo = consultar(f"""
        SELECT count(*) AS total,
               count(*) FILTER (WHERE dist_m <= 100) AS ate_100,
               count(*) FILTER (WHERE dist_m <= 250) AS ate_250,
               count(*) FILTER (WHERE dist_m <= 500) AS ate_500,
               round(percentile_cont(0.5) WITHIN GROUP (ORDER BY dist_m)::numeric) AS mediana_m,
               min(dist_m) AS minima_m
        FROM vw_escola_exposicao {filtro}""", p)[0]
    por_classe = consultar(f"""
        SELECT classe, count(*) AS n FROM vw_escola_exposicao {filtro} GROUP BY classe""", p)
    por_municipio = consultar("""
        SELECT m.nome AS municipio, count(v.id_escola) AS escolas,
               count(v.id_escola) FILTER (WHERE v.dist_m <= 500) AS ate_500,
               round(avg(v.dist_m)) AS media_m,
               (SELECT count(*) FROM setor_censitario s WHERE s.cd_mun = m.cod_ibge) AS setores,
               (SELECT round(sum(ST_Length(ST_Intersection(c.geom, l.geom)::geography))::numeric / 1000, 1)
                  FROM curso_dagua c JOIN vw_municipio_limite l ON l.cod_ibge = m.cod_ibge
                  WHERE ST_Intersects(c.geom, l.geom)) AS rede_km
        FROM municipio m LEFT JOIN vw_escola_exposicao v ON v.cod_ibge = m.cod_ibge
        GROUP BY m.cod_ibge, m.nome ORDER BY escolas DESC, m.nome""")
    return {"resumo": resumo, "por_classe": por_classe, "por_municipio": por_municipio}
