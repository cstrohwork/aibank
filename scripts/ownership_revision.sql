WITH days AS (
    SELECT *, count(*) OVER (PARTITION BY family, reporter_id, report_date, filing_date) AS same_day,
        count(accepted_at) OVER (PARTITION BY family, reporter_id, report_date, filing_date) AS timed_on_day,
        count(*) OVER (PARTITION BY family, reporter_id, report_date, filing_date, accepted_at) AS tied
    FROM filings
    /* filing cutoff */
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
    CASE WHEN baseline IS NULL THEN 'missing_baseline'
         WHEN ambiguous THEN 'ambiguous_revision'
         WHEN sequence < baseline THEN 'superseded'
         ELSE 'effective' END AS status
FROM chain
