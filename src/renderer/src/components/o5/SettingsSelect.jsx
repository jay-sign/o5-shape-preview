import { useEffect, useRef, useState } from 'react'

/**
 * Custom monochrome dropdown selector replacing native OS <select> menus inside Settings.
 */
export default function SettingsSelect({
  value,
  options = [],
  onChange,
  ariaLabel = 'Select option',
  placeholder = 'Select…',
  disabled = false,
}) {
  const [open, setOpen] = useState(false)
  const [openUp, setOpenUp] = useState(false)
  const wrapRef = useRef(null)
  const triggerRef = useRef(null)
  const optionRefs = useRef([])

  const selected = options.find((opt) => opt.value === value) || options[0]

  useEffect(() => {
    if (!open) return undefined

    const handlePointerDown = (e) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) {
        setOpen(false)
      }
    }

    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        e.stopPropagation()
        e.stopImmediatePropagation()
        setOpen(false)
        triggerRef.current?.focus()
        return
      }
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        const enabledEls = optionRefs.current.filter((el) => el && !el.disabled)
        if (!enabledEls.length) return
        e.preventDefault()
        const curIdx = enabledEls.indexOf(document.activeElement)
        const nextIdx =
          e.key === 'ArrowDown'
            ? (curIdx + 1) % enabledEls.length
            : (curIdx - 1 + enabledEls.length) % enabledEls.length
        enabledEls[nextIdx]?.focus()
      }
    }

    document.addEventListener('pointerdown', handlePointerDown)
    window.addEventListener('keydown', handleKeyDown, true)
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown)
      window.removeEventListener('keydown', handleKeyDown, true)
    }
  }, [open])

  const toggleOpen = () => {
    if (disabled) return
    if (!open && wrapRef.current) {
      const rect = wrapRef.current.getBoundingClientRect()
      const spaceBelow = window.innerHeight - rect.bottom
      const estimatedMenuH = Math.min(options.length * 44 + 24, 420)
      setOpenUp(spaceBelow < estimatedMenuH && rect.top > estimatedMenuH)
    }
    setOpen((prev) => !prev)
  }

  const handleSelect = (opt) => {
    if (!opt || opt.disabled) return
    setOpen(false)
    if (opt.value !== value) {
      onChange?.(opt.value)
    }
    triggerRef.current?.focus()
  }

  const handleTriggerKeyDown = (e) => {
    if (disabled) return
    if (!open && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      e.preventDefault()
      toggleOpen()
    }
  }

  return (
    <div
      ref={wrapRef}
      className={`st-select-wrap${open ? ' is-open' : ''}`}
    >
      <button
        ref={triggerRef}
        type="button"
        className="st-select-btn"
        aria-label={ariaLabel}
        aria-haspopup="listbox"
        aria-expanded={open}
        disabled={disabled}
        onClick={toggleOpen}
        onKeyDown={handleTriggerKeyDown}
      >
        <span className="st-select-val">
          {selected?.triggerLabel || selected?.label || placeholder}
        </span>
        <svg
          className="st-select-chev"
          width="12"
          height="12"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.1"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <polyline points="6 9 12 15 18 9" />
        </svg>
      </button>

      {open && (
        <div
          className={`st-select-menu${openUp ? ' up' : ''}`}
          role="listbox"
          aria-label={ariaLabel}
        >
          {options.map((opt, idx) => {
            const isSelected = opt.value === value
            return (
              <div key={opt.value}>
                {opt.dividerBefore && <div className="st-select-sep" role="separator" />}
                <button
                  ref={(el) => {
                    optionRefs.current[idx] = el
                  }}
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  disabled={Boolean(opt.disabled)}
                  className={`st-select-opt${isSelected ? ' on' : ''}`}
                  onClick={() => handleSelect(opt)}
                >
                  <span className="st-select-opt-copy">
                    <span className="st-select-opt-title">{opt.label}</span>
                    {opt.note && (
                      <span className="st-select-opt-note">{opt.note}</span>
                    )}
                  </span>
                  <span className="st-select-opt-check" aria-hidden="true">
                    {isSelected && (
                      <svg
                        width="13"
                        height="13"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="2.3"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      >
                        <polyline points="20 6 9 17 4 12" />
                      </svg>
                    )}
                  </span>
                </button>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
