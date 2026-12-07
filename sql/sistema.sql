-- =====================================================================
-- Objetos do sistema (SBDG "Escolas à beira d'água")
-- Rodar depois de schema.sql e dados.sql:
--   psql -U postgres -d bdg -v ON_ERROR_STOP=1 -f sql/sistema.sql
-- Pode ser executado mais de uma vez (idempotente).
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. Classes de exposição (domínio ordinal da distância à água)
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION classe_exposicao(dist_m numeric)
RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
           WHEN dist_m IS NULL THEN NULL
           WHEN dist_m <= 100 THEN 'até 100 m'
           WHEN dist_m <= 250 THEN '100 a 250 m'
           WHEN dist_m <= 500 THEN '250 a 500 m'
           ELSE 'mais de 500 m'
         END;
$$;

-- ---------------------------------------------------------------------
-- 2. View: cada escola com o curso d'água mais próximo e a distância
--    (busca KNN pelo índice GiST e distância exata em geography)
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_escola_exposicao AS
SELECT e.id_escola, e.osm_id, e.nome, e.cod_inep, e.logradouro, e.bairro,
       e.cod_ibge, m.nome AS municipio, e.cd_setor, s.situacao, s.nm_dist AS distrito,
       e.dependencia, e.dt_coleta,
       r.id_trecho AS rio_id, COALESCE(r.nome, 'Curso d''água sem nome') AS rio_nome, r.tipo AS rio_tipo,
       round(r.dist_m::numeric, 0) AS dist_m,
       classe_exposicao(round(r.dist_m::numeric, 0)) AS classe,
       e.geom
FROM escola e
JOIN municipio m        ON m.cod_ibge = e.cod_ibge
JOIN setor_censitario s ON s.cd_setor = e.cd_setor
LEFT JOIN LATERAL (
  SELECT c.id_trecho, c.nome, c.tipo, ST_Distance(e.geom::geography, c.geom::geography) AS dist_m
  FROM (SELECT * FROM curso_dagua ORDER BY geom <-> e.geom LIMIT 10) c  -- 10 candidatos pelo índice
  ORDER BY 4
  LIMIT 1
) r ON true;

-- ---------------------------------------------------------------------
-- 3. Gatilho: ao inserir/mover uma escola, o banco descobre o setor e o
--    município pela localização (ST_Within) e recusa pontos fora do recorte
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_escola_localiza()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
  v_setor varchar(20);
  v_mun   integer;
BEGIN
  SELECT s.cd_setor, s.cd_mun INTO v_setor, v_mun
  FROM setor_censitario s
  WHERE ST_Within(NEW.geom, s.geom)
  LIMIT 1;

  IF v_setor IS NULL THEN
    RAISE EXCEPTION 'O ponto informado está fora dos cinco municípios do recorte.'
      USING ERRCODE = 'check_violation';
  END IF;

  NEW.cd_setor := v_setor;
  NEW.cod_ibge := v_mun;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS escola_localiza ON escola;
CREATE TRIGGER escola_localiza
  BEFORE INSERT OR UPDATE OF geom ON escola
  FOR EACH ROW EXECUTE FUNCTION trg_escola_localiza();

-- ---------------------------------------------------------------------
-- 4. Valores padrão para escolas cadastradas pelo sistema
-- ---------------------------------------------------------------------
ALTER TABLE escola ALTER COLUMN dt_coleta   SET DEFAULT current_date;
ALTER TABLE escola ALTER COLUMN dependencia SET DEFAULT 'NAO_INFORMADA';
ALTER TABLE escola ALTER COLUMN osm_id      SET DEFAULT ('manual/' || substr(md5(random()::text), 1, 10));

-- ---------------------------------------------------------------------
-- 5. View materializada: limites municipais (dissolvidos a partir dos setores),
--    com índice espacial; os setores não mudam, então o ST_Union é feito uma vez
-- ---------------------------------------------------------------------
DO $$ BEGIN  -- versões antigas deste script criavam uma view comum
  IF EXISTS (SELECT 1 FROM pg_views WHERE viewname = 'vw_municipio_limite') THEN
    DROP VIEW vw_municipio_limite;
  END IF;
END $$;
DROP MATERIALIZED VIEW IF EXISTS vw_municipio_limite;
CREATE MATERIALIZED VIEW vw_municipio_limite AS
SELECT m.cod_ibge, m.nome, ST_Multi(ST_Union(s.geom))::geometry(MultiPolygon, 4674) AS geom
FROM municipio m
JOIN setor_censitario s ON s.cd_mun = m.cod_ibge
GROUP BY m.cod_ibge, m.nome;
CREATE UNIQUE INDEX idx_mun_limite_cod  ON vw_municipio_limite (cod_ibge);
CREATE INDEX        idx_mun_limite_geom ON vw_municipio_limite USING GIST (geom);
