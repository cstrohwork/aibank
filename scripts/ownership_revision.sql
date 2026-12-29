WITH observed AS (
    SELECT * FROM filings
    /* filing availability */
), fund_registrants AS (
    SELECT accession, reporter_id, registrant_id FROM observed WHERE family = 'fund'
    /* market fund identity context */
), conflicted_funds AS (
    -- Use all observable portfolio dates before applying the caller's period filter.
    SELECT reporter_id FROM fund_registrants
    GROUP BY reporter_id HAVING count(DISTINCT registrant_id) > 1
), days AS (
    SELECT *, count(*) OVER (PARTITION BY family, reporter_id, report_date, filing_date) AS same_day,
        count(accepted_at) OVER (PARTITION BY family, reporter_id, report_date, filing_date) AS timed_on_day,
        count(*) OVER (PARTITION BY family, reporter_id, report_date, filing_date, accepted_at) AS tied
    FROM observed
    /* filing scope */
), ordered AS (
    SELECT *, row_number() OVER (
        PARTITION BY family, reporter_id, report_date
        ORDER BY filing_date, accepted_at NULLS LAST, accession
    ) AS sequence
    FROM days
), baselines AS (
    SELECT *, max(sequence) FILTER (WHERE revision IN ('original', 'replace')
        AND (same_day = 1 OR (timed_on_day = same_day AND tied = 1))) OVER (
        PARTITION BY family, reporter_id, report_date
    ) AS baseline
    FROM ordered
), chain AS (
    SELECT *, bool_or(coalesce(sequence >= baseline, true) AND (
        revision = 'unknown' OR (same_day > 1 AND (timed_on_day <> same_day OR tied > 1))
    )) OVER (PARTITION BY family, reporter_id, report_date) AS ambiguous
    FROM baselines
)
SELECT accession, reporter_id, family, report_date,
    CASE WHEN family = 'fund' AND reporter_id IN (SELECT reporter_id FROM conflicted_funds)
             THEN 'ambiguous_revision'
         WHEN baseline IS NULL THEN 'missing_baseline'
         WHEN ambiguous THEN 'ambiguous_revision'
         WHEN sequence < baseline THEN 'superseded'
         /* market fund identity holds */
         /* market selected revision holds */
         ELSE 'effective' END AS status
FROM chain
