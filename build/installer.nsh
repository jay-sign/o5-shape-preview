; Custom NSIS installer overrides for o5 Shape
; Override the auto-calculated size (~64GB) with a realistic ~3 GB value
!ifdef ESTIMATED_SIZE
  !undef ESTIMATED_SIZE
!endif
!define ESTIMATED_SIZE 3145728
