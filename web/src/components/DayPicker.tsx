import { day } from '../lib/format'

interface Props {
  days: string[]
  value: string
  onChange: (day: string) => void
  label: string
}

/** One button per day. Arrow keys work because these are radio inputs. */
export function DayPicker({ days, value, onChange, label }: Props) {
  return (
    <fieldset className="days">
      <legend className="visually-hidden">{label}</legend>
      {days.map((d) => {
        const [weekday, date] = [day(d).split(' ')[0]?.replace(',', ''), Number(d.slice(8))]
        return (
          <label key={d} className={d === value ? 'is-on' : undefined}>
            <input type="radio" name={label} checked={d === value} onChange={() => onChange(d)} />
            <span>{weekday}</span>
            <b>{date}</b>
          </label>
        )
      })}
    </fieldset>
  )
}
