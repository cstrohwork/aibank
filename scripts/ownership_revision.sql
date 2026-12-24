WITH days AS (
    SELECT *, count(*) OVER (PARTITION BY family, reporter_id, report_date, filing_date) AS same_day,
        count(accepted_at) OVER (PARTITION BY family, reporter_id, report_date, filing_date) AS timed_on_day,
        count(*) FILTER (WHERE revision = 'original') OVER (
            PARTITION BY family, reporter_id, report_date, filing_date) AS originals_on_day,
        count(*) OVER (PARTITION BY family, reporter_id, report_date, filing_date, accepted_at) AS tied
    FROM filings
    /* filing cutoff */
), ordered AS (
    SELECT *, family = 'fund' AND revision = 'original' AND originals_on_day > 1 AS competing_fund_original,
        (same_day = 1 OR (timed_on_day = same_day AND tied = 1)) AS order_is_verified,
        row_number() OVER (
        PARTITION BY family, reporter_id, report_date
        ORDER BY filing_date, accepted_at NULLS LAST, accession
    ) AS sequence
    FROM days
), baselines AS (
    -- Acceptance order establishes timing. Competing fund originals require a later explicit amendment.
    SELECT *, max(sequence) FILTER (WHERE revision IN ('original', 'replace')
        AND order_is_verified AND NOT competing_fund_original) OVER fund_or_firm AS baseline,
        max(sequence) FILTER (WHERE competing_fund_original) OVER fund_or_firm AS last_competing_original,
        max(sequence) FILTER (WHERE revision = 'replace' AND order_is_verified) OVER fund_or_firm
            AS last_verified_replacement
    FROM ordered
    WINDOW fund_or_firm AS (PARTITION BY family, reporter_id, report_date)
), chain AS (
    SELECT *, bool_or(coalesce(sequence >= baseline, true) AND (
        revision = 'unknown' OR NOT order_is_verified
    )) OVER (PARTITION BY family, reporter_id, report_date)
        OR coalesce(last_competing_original > coalesce(last_verified_replacement, 0), false) AS ambiguous
    FROM baselines
)
SELECT accession, reporter_id, family, report_date,
    CASE WHEN baseline IS NULL THEN 'missing_baseline'
         WHEN ambiguous THEN 'ambiguous_revision'
         WHEN sequence < baseline THEN 'superseded'
         ELSE 'effective' END AS status
FROM chain
