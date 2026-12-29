// Which photo each breakpoint of the NFL game page hero shows, and so whose credit goes under
// it. The desktop slot and the phone slot can hold different files by different creators, and
// either can fail to load on its own, so each breakpoint credits only the photo it displays.
export interface Credited { id: string }

export function heroSlots<T extends Credited>(desktop: T | null | undefined, phone: T | null | undefined,
  failed: ReadonlySet<string> = new Set()): { desktop: T | null; phone: T | null } {
  const shown = (image: T | null | undefined) => (image && !failed.has(image.id) ? image : null)
  return { desktop: shown(desktop), phone: shown(phone) }
}
