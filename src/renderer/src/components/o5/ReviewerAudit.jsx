import React, { memo } from 'react'

export const ReviewerAudit = memo(function ReviewerAudit({
  review,
  score,
  checks = []
}) {
  if (!review && (!checks || checks.length === 0)) {
    return null
  }

  let displayChecks = checks
  let displayScore = score || 'Passed'

  if (typeof review === 'object' && review !== null) {
    const isPass = (review.verdict === 'PASS' || review.is_approved) && (!review.blockers || review.blockers.length === 0)
    displayScore = isPass ? '10 / 10' : 'FAIL'

    if (!displayChecks || displayChecks.length === 0) {
      displayChecks = []
      if (Array.isArray(review.verified)) {
        for (const item of review.verified) {
          const label = typeof item === 'string' ? item : item?.label || item?.target || ''
          if (label) displayChecks.push({ label, value: 'Verified' })
        }
      }
      if (Array.isArray(review.blockers)) {
        for (const b of review.blockers) {
          const label = b.target ? `[${b.target}] ${b.issue}` : (b.issue || 'Blocker')
          displayChecks.push({ label, value: 'Blocker' })
        }
      }
      if (Array.isArray(review.majors)) {
        for (const m of review.majors) {
          const label = m.target ? `[${m.target}] ${m.issue}` : (m.issue || 'Major Issue')
          displayChecks.push({ label, value: 'Fix Needed' })
        }
      }
      if (displayChecks.length === 0 && review.summary) {
        displayChecks.push({ label: review.summary, value: isPass ? 'Verified' : 'Pending' })
      }
    }
  } else if (typeof review === 'string') {
    if (review.includes('**Verdict:** PASS') || review.includes('Verdict: PASS')) {
      displayScore = '10 / 10'
    } else if (review.includes('**Verdict:** FAIL') || review.includes('Verdict: FAIL')) {
      displayScore = 'FAIL'
    }

    if (!displayChecks || displayChecks.length === 0) {
      // Normalize escaped and unescaped newlines
      const normalized = review.replace(/\\r\\n/g, '\n').replace(/\\n/g, '\n').replace(/\r\n/g, '\n')
      const lines = normalized.split('\n')
      
      const checkboxLines = lines.filter((l) => /- \[[x ]\]/i.test(l.trim()))
      if (checkboxLines.length > 0) {
        displayChecks = checkboxLines.map((l) => {
          const isChecked = /- \[x\]/i.test(l)
          const cleanLabel = l.replace(/^-\s*\[[x ]\]\s*/i, '').replace(/\*\*/g, '').trim()
          return {
            label: cleanLabel,
            value: isChecked ? 'Verified' : 'Pending'
          }
        }).filter(c => c.label.length > 0)
      } else {
        const bulletLines = lines.filter((l) => l.trim().startsWith('- ') || l.trim().startsWith('* '))
        if (bulletLines.length > 0) {
          displayChecks = bulletLines.slice(0, 8).map((l) => {
            const raw = l.trim().replace(/^[-*]\s*/, '').replace(/\*\*/g, '').trim()
            return {
              label: raw,
              value: 'Verified'
            }
          }).filter(c => c.label.length > 0)
        }
      }
    }
  }

  // If no real checks found, do not render a fake checklist
  if (!displayChecks || displayChecks.length === 0) {
    return null
  }

  return (
    <details className="o5-aud" open>
      <summary>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ width: 16, height: 16 }}>
          <polyline points="20 6 9 17 4 12" />
        </svg>
        Independent review {displayScore === 'FAIL' ? 'findings' : 'passed'} <b>{displayScore}</b>
        <i>{displayChecks.length} {displayChecks.length === 1 ? 'item' : 'items'} audited</i>
      </summary>
      <ul>
        {displayChecks.map((c, i) => (
          <li key={i}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <polyline points="20 6 9 17 4 12" />
            </svg>
            <span>{c.label}</span>
            {c.value && <em>{c.value}</em>}
          </li>
        ))}
      </ul>
    </details>
  )
})
