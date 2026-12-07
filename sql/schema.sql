CREATE EXTENSION IF NOT EXISTS postgis;

-- ============ TABELAS DE DOMINIO (sem geometria) ============
CREATE TABLE municipio (
  cod_ibge integer      PRIMARY KEY CHECK (cod_ibge BETWEEN 1000000 AND 9999999),
  nome     varchar(100) NOT NULL UNIQUE,
  uf       char(2)      NOT NULL DEFAULT 'MG'
);

CREATE TABLE dependencia_administrativa (
  codigo    varchar(15) PRIMARY KEY,
  descricao varchar(80) NOT NULL
);

-- ============ TABELAS ESPACIAIS ============
CREATE TABLE setor_censitario (
  cd_setor    varchar(20)  PRIMARY KEY,
  situacao    varchar(30)  NOT NULL,
  cd_sit      varchar(10),
  cd_tipo     varchar(10),
  area_km2    numeric(14,6) CHECK (area_km2 >= 0),
  cd_mun      integer      NOT NULL REFERENCES municipio(cod_ibge),
  nm_dist     varchar(150),
  nm_subdist  varchar(150),
  cd_bairro   varchar(20),
  nm_bairro   varchar(150),
  geom        geometry(MultiPolygon, 4674) NOT NULL,
  CONSTRAINT ck_setor_geom CHECK (ST_IsValid(geom) AND NOT ST_IsEmpty(geom))
);

CREATE TABLE escola (
  id_escola   serial       PRIMARY KEY,
  osm_id      varchar(30)  NOT NULL UNIQUE,
  nome        varchar(200) NOT NULL,
  cod_inep    varchar(20),
  logradouro  varchar(200),
  bairro      varchar(150),
  cod_ibge    integer      NOT NULL REFERENCES municipio(cod_ibge),
  cd_setor    varchar(20)  NOT NULL REFERENCES setor_censitario(cd_setor),
  dependencia varchar(15)  NOT NULL REFERENCES dependencia_administrativa(codigo),
  dt_coleta   date         NOT NULL,
  geom        geometry(Point, 4674) NOT NULL,
  CONSTRAINT ck_escola_geom CHECK (ST_IsValid(geom) AND NOT ST_IsEmpty(geom))
);

CREATE TABLE curso_dagua (
  id_trecho    serial      PRIMARY KEY,
  osm_id       varchar(30) NOT NULL UNIQUE,
  nome         varchar(150),
  tipo         varchar(10) NOT NULL CHECK (tipo IN ('RIO','CORREGO','OUTRO')),
  intermitente boolean,
  extensao_km  numeric(10,3) CHECK (extensao_km >= 0),
  fonte        varchar(10) NOT NULL,
  dt_coleta    date        NOT NULL,
  geom         geometry(MultiLineString, 4674) NOT NULL,
  CONSTRAINT ck_curso_geom CHECK (ST_IsValid(geom) AND NOT ST_IsEmpty(geom))
);

-- ============ INDICES ============
CREATE INDEX idx_setor_geom  ON setor_censitario USING GIST (geom);
CREATE INDEX idx_escola_geom ON escola           USING GIST (geom);
CREATE INDEX idx_curso_geom  ON curso_dagua      USING GIST (geom);
CREATE INDEX idx_setor_mun   ON setor_censitario (cd_mun);
CREATE INDEX idx_escola_setor ON escola (cd_setor);