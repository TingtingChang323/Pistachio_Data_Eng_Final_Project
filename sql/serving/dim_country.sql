-- serving.dim_country: one row per country, keyed by UN M49 code.
--
-- FAOSTAT identifies countries by M49, USDA PSD by its own two-letter codes, and ACP
-- by printed English names. This table maps all three to one key and adds the
-- groupings the analysis uses:
--   role            producer   grows pistachios for export (PSD production > 0, plus Afghanistan)
--                   reexporter trades pistachios it does not grow (FAO exports with no production)
--                   other      everyone else
--   is_eu27         member of the European Union of 27, which PSD reports as one region (E4)
--   analysis_group  European Union for EU-27 members, Greater China for mainland China,
--                   Hong Kong, and Macao, otherwise the country itself
-- Countries come from the FAO trade and producer price tables plus every mapped code,
-- so a mistyped code shows up as a row with no name (see sql/quality_checks/serving_checks.sql).

DROP TABLE IF EXISTS serving.dim_country;

CREATE TABLE serving.dim_country AS
WITH fao_names AS (
    -- Names as printed in the FAO data, latest year first.
    SELECT DISTINCT ON (m49) m49, name
    FROM (
        SELECT reporter_m49 AS m49, reporter_name AS name, year FROM clean.fao_pistachio_trade
        UNION ALL
        SELECT partner_m49, partner_name, year FROM clean.fao_pistachio_trade
        UNION ALL
        SELECT area_m49, area_name, year FROM clean.fao_pistachio_producer_prices
    ) AS named
    ORDER BY m49, year DESC
),
code_list_names AS (
    -- Fallback for countries that appear only in the FAO code lists.
    -- Code lists print the M49 code with a leading apostrophe and use "; " where the data uses ", ".
    SELECT DISTINCT ON (m49) m49, replace(payload ->> 2, '; ', ', ') AS name
    FROM (
        SELECT ltrim(payload ->> 1, '''') AS m49, payload
        FROM raw.fao_trade_code_lists
        WHERE code_list IN ('reporter_countries', 'partner_countries')
    ) AS listed
    ORDER BY m49
),
psd_codes (psd_geo_code, m49) AS (
    -- PSD also reports the European Union as region E4; it has no M49 code and stays out.
    VALUES
        ('AS', '036'), ('CA', '124'), ('CH', '156'), ('EG', '818'), ('GR', '300'),
        ('HK', '344'), ('IN', '356'), ('IR', '364'), ('IS', '376'), ('IT', '380'),
        ('IZ', '368'), ('JA', '392'), ('JO', '400'), ('KZ', '398'), ('LE', '422'),
        ('MX', '484'), ('PK', '586'), ('RS', '643'), ('SA', '682'), ('SY', '760'),
        ('TC', '784'), ('TU', '792'), ('TW', '158'), ('UK', '826'), ('UP', '804'),
        ('US', '840'), ('VM', '704')
),
acp_names (acp_name, m49) AS (
    VALUES
        ('Algeria', '012'), ('Argentina', '032'), ('Australia', '036'), ('Bahrain', '048'),
        ('Belgium', '056'), ('Bosnia and Herzegovina', '070'), ('Brazil', '076'),
        ('Bulgaria', '100'), ('Canada', '124'), ('Chile', '152'), ('China', '156'),
        ('Colombia', '170'), ('Costa Rica', '188'), ('Croatia', '191'), ('Cyprus', '196'),
        ('Czech Republic', '203'), ('Denmark', '208'), ('Ecuador', '218'), ('Egypt', '818'),
        ('Estonia', '233'), ('France', '250'), ('Fr. Polynesia (Tahiti)', '258'),
        ('Georgia', '268'), ('Germany', '276'), ('Greece', '300'), ('Guatemala', '320'),
        ('Hong Kong', '344'), ('India', '356'), ('Indonesia', '360'), ('Israel', '376'),
        ('Italy', '380'), ('Japan', '392'), ('Jordan', '400'), ('Korea, South', '410'),
        ('Kuwait', '414'), ('Latvia', '428'), ('Lebanon', '422'), ('Lithuania', '440'),
        ('Luxembourg', '442'), ('Malaysia', '458'), ('Mexico', '484'), ('Morocco', '504'),
        ('Netherlands', '528'), ('New Zealand', '554'), ('Norway', '578'), ('Peru', '604'),
        ('Philippines', '608'), ('Poland', '616'), ('Portugal', '620'), ('Qatar', '634'),
        ('Romania', '642'), ('Russia', '643'), ('Saudi Arabia', '682'), ('Singapore', '702'),
        ('South Africa', '710'), ('Spain', '724'), ('Sweden', '752'), ('Switzerland', '756'),
        ('Taiwan', '158'), ('Thailand', '764'), ('Turkey', '792'), ('Ukraine', '804'),
        ('United Arab Emirates', '784'), ('United Kingdom', '826'), ('Venezuela', '862'),
        ('Vietnam', '704')
),
eu27 (m49) AS (
    VALUES
        ('040'), ('056'), ('100'), ('191'), ('196'), ('203'), ('208'), ('233'), ('246'),
        ('250'), ('276'), ('300'), ('348'), ('372'), ('380'), ('428'), ('440'), ('442'),
        ('470'), ('528'), ('616'), ('620'), ('642'), ('703'), ('705'), ('724'), ('752')
),
roles (m49, role) AS (
    VALUES
        -- Producers: United States, Iran, Türkiye, Syria, Afghanistan, and the EU growers.
        ('840', 'producer'), ('364', 'producer'), ('792', 'producer'), ('760', 'producer'),
        ('004', 'producer'), ('300', 'producer'), ('380', 'producer'), ('724', 'producer'),
        -- Re-exporters: Hong Kong, Germany, Belgium, Netherlands, UAE, mainland China, Viet Nam.
        ('344', 'reexporter'), ('276', 'reexporter'), ('056', 'reexporter'), ('528', 'reexporter'),
        ('784', 'reexporter'), ('156', 'reexporter'), ('704', 'reexporter')
),
greater_china (m49) AS (
    VALUES ('156'), ('344'), ('446')
),
all_codes AS (
    SELECT m49 FROM fao_names
    UNION SELECT m49 FROM psd_codes
    UNION SELECT m49 FROM acp_names
    UNION SELECT m49 FROM eu27
    UNION SELECT m49 FROM roles
)
SELECT
    c.m49,
    COALESCE(f.name, l.name) AS country_name,
    p.psd_geo_code,
    a.acp_name,
    e.m49 IS NOT NULL AS is_eu27,
    COALESCE(r.role, 'other') AS role,
    CASE
        WHEN e.m49 IS NOT NULL THEN 'European Union'
        WHEN g.m49 IS NOT NULL THEN 'Greater China'
        ELSE COALESCE(f.name, l.name)
    END AS analysis_group
FROM all_codes AS c
LEFT JOIN fao_names AS f ON f.m49 = c.m49
LEFT JOIN code_list_names AS l ON l.m49 = c.m49
LEFT JOIN psd_codes AS p ON p.m49 = c.m49
LEFT JOIN acp_names AS a ON a.m49 = c.m49
LEFT JOIN eu27 AS e ON e.m49 = c.m49
LEFT JOIN roles AS r ON r.m49 = c.m49
LEFT JOIN greater_china AS g ON g.m49 = c.m49;

ALTER TABLE serving.dim_country
    ADD PRIMARY KEY (m49),
    ADD UNIQUE (psd_geo_code),
    ADD UNIQUE (acp_name),
    ADD CHECK (role IN ('producer', 'reexporter', 'other'));
