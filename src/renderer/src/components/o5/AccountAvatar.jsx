import { useEffect, useState } from 'react'

/**
 * Shared circular user avatar with safe cached `data:image/` rendering and
 * seamless monochrome initial / outline fallback on error or missing photo.
 */
export default function AccountAvatar({
  src = '',
  email = '',
  name = '',
  size = 28,
  signedIn = true,
  className = '',
}) {
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    setFailed(false)
  }, [src])

  const initial = String(name || email || 'A').trim().charAt(0).toUpperCase() || 'A'
  const showImg = Boolean(signedIn && src && src.startsWith('data:image/') && !failed)

  return (
    <span
      className={`o5-avatar${signedIn ? '' : ' is-guest'}${className ? ` ${className}` : ''}`}
      style={{ width: size, height: size, fontSize: Math.round(size * 0.43) }}
      aria-hidden="true"
    >
      {showImg ? (
        <img
          src={src}
          alt=""
          draggable={false}
          onError={() => setFailed(true)}
        />
      ) : signedIn ? (
        <span>{initial}</span>
      ) : (
        <svg
          width={Math.round(size * 0.5)}
          height={Math.round(size * 0.5)}
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
          <circle cx="12" cy="7" r="4" />
        </svg>
      )}
    </span>
  )
}
