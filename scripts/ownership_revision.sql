WITH days AS (
    SELECT *, count(*) OVER (PARTITION BY family, reporter_id, report_date, filing_date) AS same_day,
        count(accepted_at) OVER (PARTITION BY family, reporter_id, report_date, filing_date) AS timed_on_day,
        count(*) OVER (PARTITION BY family, reporter_id, report_date, filing_date, accepted_at) AS tied
    FROM filings
    /* filing cutoff */
), ordered AS (
    SELECT *,
        (same_day = 1 OR (timed_on_day = same_day AND tied = 1)) AS order_is_verified,
        row_number() OVER filing_sequence AS sequence,
        count(*) FILTER (WHERE revision = 'original') OVER filing_sequence AS originals_to_date,
        count(accepted_at) FILTER (WHERE revision = 'original') OVER filing_sequence AS timed_originals,
        max(accepted_at) FILTER (WHERE revision = 'original') OVER filing_sequence AS latest_original_acceptance
    FROM days
    WINDOW filing_sequence AS (
        PARTITION BY family, reporter_id, report_date ORDER BY filing_date, accepted_at NULLS LAST, accession
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    )
), classified AS (
    SELECT *, family = 'fund' AND revision = 'original' AND originals_to_date > 1 AS competing_fund_original
    FROM ordered
), baselines AS (
    -- Competing fund originals require an explicit replacement across filing days as well as within one day.
    SELECT *, max(sequence) FILTER (WHERE revision IN ('original', 'replace')
        AND order_is_verified AND NOT competing_fund_original) OVER fund_or_firm AS baseline,
        max(sequence) FILTER (WHERE competing_fund_original) OVER fund_or_firm AS last_competing_original,
        max(sequence) FILTER (WHERE revision = 'replace' AND order_is_verified
            AND timed_originals = originals_to_date AND accepted_at > latest_original_acceptance)
            OVER fund_or_firm AS last_verified_replacement
    FROM classified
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
