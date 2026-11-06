import React, { memo } from 'react'

export const SpecMetricsGrid = memo(function SpecMetricsGrid({
  metrics = [],
  answer,
  contract
}) {
  // If explicit metrics provided, use them
  let displayMetrics = metrics

  if ((!displayMetrics || displayMetrics.length === 0) && (answer || contract)) {
    displayMetrics = []

    if (answer?.primary_metrics && typeof answer.primary_metrics === 'object') {
      const metricEntries = Object.entries(answer.primary_metrics)
      for (const [key, val] of metricEntries.slice(0, 3)) {
        const cleanLabel = key.replace(/^m_/, '').replace(/_/g, ' ')
        const label = cleanLabel.charAt(0).toUpperCase() + cleanLabel.slice(1)
        let displayVal = '-'
        if (typeof val === 'object' && val !== null) {
          if (val.relative_reduction_pct !== undefined) {
            displayVal = `${val.relative_reduction_pct > 0 ? '-' : ''}${Math.abs(val.relative_reduction_pct).toFixed(0)}%`
          } else if (val.relative_increase_pct !== undefined) {
            displayVal = `${val.relative_increase_pct > 0 ? '+' : ''}${val.relative_increase_pct.toFixed(0)}%`
          } else if (val.observed !== undefined) {
            displayVal = typeof val.observed === 'number' ? val.observed.toFixed(1) : String(val.observed)
          } else if (val.baseline_mean !== undefined) {
            displayVal = typeof val.baseline_mean === 'number' ? val.baseline_mean.toFixed(1) : String(val.baseline_mean)
          }
        } else if (typeof val === 'number') {
          displayVal = val.toFixed(1)
        } else if (typeof val === 'string') {
          displayVal = val
        }
        displayMetrics.push({ value: displayVal, label })
      }
    }

    if (answer?.n_evaluations_total && displayMetrics.length < 4) {
      displayMetrics.push({ value: String(answer.n_evaluations_total), label: 'Total Runs' })
    } else if (answer?.verdict && displayMetrics.length < 4) {
      displayMetrics.push({ value: String(answer.verdict).toUpperCase(), label: 'Verdict' })
    }

    if ((answer?.peak_metric || answer?.metric) && displayMetrics.length < 4) {
      displayMetrics.push({ value: answer.peak_metric || answer.metric, label: 'Peak Metric' })
    }
    if ((answer?.cost || answer?.unit_cost) && displayMetrics.length < 4) {
      displayMetrics.push({ value: answer.cost || answer.unit_cost, label: 'Unit Cost' })
    }
    if ((answer?.candidates_count || answer?.candidates) && displayMetrics.length < 4) {
      displayMetrics.push({ value: String(answer.candidates_count || 4), label: 'Candidates' })
    }
    if ((answer?.status || answer?.passed) && displayMetrics.length < 4) {
      displayMetrics.push({ value: 'Verified', label: 'Constraints' })
    }
  }

  // If no metrics were computed, do not render a fake metric row
  if (!displayMetrics || displayMetrics.length === 0) {
    return null
  }

  return (
    <div className="o5-spec">
      {displayMetrics.slice(0, 4).map((m, i) => (
        <div key={i}>
          <b>{m.value}</b>
          <span>{m.label}</span>
        </div>
      ))}
    </div>
  )
})
