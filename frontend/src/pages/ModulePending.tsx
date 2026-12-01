// Página honesta para módulos ainda não implementados: sem botões falsos nem dados fictícios.

interface Props {
  title: string
  description: string
  phase: string
  items: string[]
}

export function ModulePending({ title, description, phase, items }: Props) {
  return (
    <section className="max-w-3xl">
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      <p className="mt-2 text-slate-400">{description}</p>
      <div className="mt-6 rounded-xl border border-amber-500/30 bg-amber-500/5 p-5">
        <p className="text-sm font-medium text-amber-300">Pendente — previsto para a {phase}</p>
        <p className="mt-1 text-sm text-slate-400">Este módulo ainda não foi implementado. O que vai entrar:</p>
        <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-300">
          {items.map((i) => (
            <li key={i}>{i}</li>
          ))}
        </ul>
      </div>
    </section>
  )
}
