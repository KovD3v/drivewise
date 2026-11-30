import type { ListPrice } from '@/api/drivewise'
import { Card, KeyValue } from '@/components/vehicle/primitives'
import { safeHttpsUrl } from '@/lib/safe-url'
import { listPriceNotes, listPriceRows } from '@/lib/vehicle-format'
import type { Credit } from '@/services/vehicleService'

/** The list price with its date, notes and a link to the price list. Never an offer. */
export function ListPricePanel({ price }: { price: ListPrice }) {
  const sourceUrl = safeHttpsUrl(price.source_url)
  return (
    <Card>
      <KeyValue rows={listPriceRows(price)} columns={1} />
      <ul className="mt-5 space-y-2 text-[0.85rem] text-muted-foreground">
        {listPriceNotes(price).map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
      {sourceUrl ? (
        <a
          className="mt-4 inline-flex text-[0.85rem] font-medium text-foreground underline underline-offset-4"
          href={sourceUrl}
          rel="noopener noreferrer"
          target="_blank"
        >
          Apri il listino di {price.source_name}
        </a>
      ) : (
        <p className="mt-4 text-[0.85rem] text-muted-foreground">Fonte: listino di {price.source_name}</p>
      )}
    </Card>
  )
}

/** One line per licensed source: its name, a link when there is one, and its licence. */
export function SourceCredits({ credits, className }: { credits: Credit[]; className?: string }) {
  const unique = new Map<string, Credit>()
  for (const credit of credits) {
    if (credit.license && !unique.has(credit.name)) unique.set(credit.name, credit)
  }
  if (unique.size === 0) return null
  return (
    <div className={className}>
      <h3 className="text-[0.8rem] font-semibold tracking-[0.12em] text-muted-foreground uppercase">
        Fonti dei dati
      </h3>
      <ul className="mt-3 space-y-2 text-[0.85rem]">
        {[...unique.values()].map((credit) => {
          const url = safeHttpsUrl(credit.url)
          return (
          <li key={credit.name} className="flex flex-wrap gap-x-2">
            {url ? (
              <a
                className="font-medium text-foreground underline underline-offset-4"
                href={url}
                rel="noopener noreferrer"
                target="_blank"
              >
                {credit.name}
              </a>
            ) : (
              <span className="font-medium text-foreground">{credit.name}</span>
            )}
            <span className="text-muted-foreground">Licenza: {credit.license}</span>
          </li>
          )
        })}
      </ul>
    </div>
  )
}
