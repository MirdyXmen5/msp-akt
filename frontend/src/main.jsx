import React, { useEffect, useMemo, useState } from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { Download, FileSpreadsheet, Loader2, Sparkles, Upload } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import './i18n'
import './style.css'
import { api } from './api'

const emptyForm = {
  name: '',
  inventory_number: '',
  unit: '',
  quantity: '',
  sender_name: '',
  sender_position: '',
  receiver_name: '',
  receiver_position: '',
  note: '',
}

const fields = [
  ['name', 'Наименование/характеристика', 'equipment-options'],
  ['inventory_number', 'Инвентарный номер'],
  ['unit', 'Ед. измерения'],
  ['quantity', 'Количество (масса)'],
  ['sender_name', 'ФИО сдающего', 'employee-options'],
  ['sender_position', 'Должность сдающего'],
  ['receiver_name', 'ФИО принимающего', 'employee-options'],
  ['receiver_position', 'Должность принимающего'],
  ['note', 'Примечание'],
]

function App() {
  const { t } = useTranslation()
  const [form, setForm] = useState(emptyForm)
  const [equipment, setEquipment] = useState([])
  const [employees, setEmployees] = useState([])
  const [status, setStatus] = useState('')
  const [loading, setLoading] = useState(false)
  const [assistantQuery, setAssistantQuery] = useState('')
  const [assistantAnswer, setAssistantAnswer] = useState('')

  const sortedEquipment = useMemo(
    () => [...equipment].sort((a, b) => (a.label || a.name).localeCompare(b.label || b.name, 'ru')),
    [equipment],
  )
  const sortedEmployees = useMemo(
    () =>
      [...employees].sort((a, b) =>
        (a.label || a.employee_name).localeCompare(b.label || b.employee_name, 'ru'),
      ),
    [employees],
  )

  useEffect(() => {
    refreshSuggestions('')
  }, [])

  async function refreshSuggestions(query, kind = 'all') {
    const requests =
      kind === 'all'
        ? [
            api.get('/api/suggestions', { params: { q: query, kind: 'equipment' } }),
            api.get('/api/suggestions', { params: { q: query, kind: 'employee' } }),
          ]
        : [api.get('/api/suggestions', { params: { q: query, kind } })]

    const responses = await Promise.all(requests)
    if (kind === 'employee') {
      setEmployees(responses[0].data)
    } else if (kind === 'equipment') {
      setEquipment(responses[0].data)
    } else {
      setEquipment(responses[0].data)
      setEmployees(responses[1].data)
    }
  }

  function patchForm(name, value) {
    setForm((current) => ({ ...current, [name]: value }))
  }

  function findEquipmentByValue(value) {
    const exactLabel = sortedEquipment.find((item) => item.label === value)
    if (exactLabel) return exactLabel

    const exactName = sortedEquipment.filter((item) => item.name === value)
    return exactName.length === 1 ? exactName[0] : null
  }

  function findEmployeeByValue(value) {
    const exactLabel = sortedEmployees.find((item) => item.label === value)
    if (exactLabel) return exactLabel

    const exactName = sortedEmployees.filter((item) => item.employee_name === value)
    return exactName.length === 1 ? exactName[0] : null
  }

  function applyEquipmentSelection(selected) {
    setForm((current) => ({
      ...current,
      name: selected.name,
      inventory_number: selected.inventory_number || '',
      quantity: selected.quantity || current.quantity,
      sender_name: selected.employee_name || current.sender_name,
      sender_position: selected.position || current.sender_position,
    }))
  }

  function applyEmployeeSelection(fieldName, selected) {
    setForm((current) => ({
      ...current,
      [fieldName]: selected.employee_name,
      [fieldName === 'sender_name' ? 'sender_position' : 'receiver_position']:
        selected.position || current[fieldName === 'sender_name' ? 'sender_position' : 'receiver_position'],
    }))
  }

  async function handleChange(event) {
    const { name, value } = event.target
    patchForm(name, value)
    if (name === 'name') {
      const selected = findEquipmentByValue(value)
      if (selected) applyEquipmentSelection(selected)
      await refreshSuggestions(selected?.name || value, 'equipment')
    }
    if (name === 'sender_name' || name === 'receiver_name') {
      const selected = findEmployeeByValue(value)
      if (selected) applyEmployeeSelection(name, selected)
      await refreshSuggestions(selected?.employee_name || value, 'employee')
    }
  }

  function handleBlur(event) {
    const { name, value } = event.target
    if (name === 'name') {
      const selected = findEquipmentByValue(value)
      if (selected) applyEquipmentSelection(selected)
    }

    if (name === 'sender_name' || name === 'receiver_name') {
      const selected = findEmployeeByValue(value)
      if (selected) applyEmployeeSelection(name, selected)
    }
  }

  async function uploadMol(event) {
    const file = event.target.files?.[0]
    if (!file) return

    const data = new FormData()
    data.append('file', file)
    setStatus('Загружаю новую базу...')
    await api.post('/api/upload-mol', data)
    await refreshSuggestions('')
    setStatus('MOL.xlsx обновлен')
    event.target.value = ''
  }

  async function generateAct(event) {
    event.preventDefault()
    setLoading(true)
    setStatus('Формирую PDF...')
    try {
      const response = await api.post('/api/generate-act', form, { responseType: 'blob' })
      const url = URL.createObjectURL(response.data)
      const link = document.createElement('a')
      link.href = url
      link.download = 'akt-vnutrennego-peremeshcheniya.pdf'
      link.click()
      URL.revokeObjectURL(url)
      setStatus('PDF готов')
    } finally {
      setLoading(false)
    }
  }

  async function askAssistant() {
    if (!assistantQuery.trim()) return
    setAssistantAnswer('Думаю...')
    const response = await api.post('/api/assistant', { query: assistantQuery })
    setAssistantAnswer(response.data.answer)
  }

  return (
    <main className="min-h-screen bg-zinc-50 text-zinc-950">
      <section className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-6">
        <header className="flex flex-col gap-4 border-b border-zinc-200 pb-5 md:flex-row md:items-center md:justify-between">
          <div>
            <h1 className="text-2xl font-semibold tracking-normal md:text-3xl">{t('title')}</h1>
            <p className="mt-1 text-sm text-zinc-600">Заполнение шаблона, автопоиск по МОЛ и экспорт в PDF</p>
          </div>

          <label className="inline-flex h-10 cursor-pointer items-center justify-center gap-2 rounded-md border border-zinc-300 bg-white px-4 text-sm font-medium shadow-sm hover:bg-zinc-100">
            <Upload size={17} />
            Загрузить МОЛ
            <input className="sr-only" type="file" accept=".xlsx" onChange={uploadMol} />
          </label>
        </header>

        <div className="grid gap-5 lg:grid-cols-[1fr_340px]">
          <form className="grid gap-4 rounded-md border border-zinc-200 bg-white p-4 shadow-sm" onSubmit={generateAct}>
            <datalist id="equipment-options">
              {sortedEquipment.map((item) => (
                <option key={item.id || `${item.name}-${item.inventory_number}`} value={item.label || item.name}>
                  {item.inventory_number}
                </option>
              ))}
            </datalist>
            <datalist id="employee-options">
              {sortedEmployees.map((item) => (
                <option key={item.id || `${item.employee_name}-${item.position}`} value={item.label || item.employee_name}>
                  {item.position}
                </option>
              ))}
            </datalist>

            <div className="grid gap-4 md:grid-cols-2">
              {fields.map(([name, label, list]) => (
                <label key={name} className={name === 'note' || name === 'name' ? 'md:col-span-2' : ''}>
                  <span className="mb-1 block text-sm font-medium text-zinc-700">{label}</span>
                  <input
                    className="h-10 w-full rounded-md border border-zinc-300 bg-white px-3 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-100"
                    name={name}
                    value={form[name]}
                    list={list}
                    onChange={handleChange}
                    onBlur={handleBlur}
                  />
                </label>
              ))}
            </div>

            <div className="flex flex-col gap-3 border-t border-zinc-200 pt-4 sm:flex-row sm:items-center sm:justify-between">
              <span className="min-h-5 text-sm text-zinc-600">{status}</span>
              <button
                className="inline-flex h-10 items-center justify-center gap-2 rounded-md bg-emerald-700 px-4 text-sm font-semibold text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:bg-zinc-400"
                disabled={loading}
                type="submit"
              >
                {loading ? <Loader2 className="animate-spin" size={17} /> : <Download size={17} />}
                Сформировать PDF
              </button>
            </div>
          </form>

          <aside className="rounded-md border border-zinc-200 bg-white p-4 shadow-sm">
            <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-zinc-800">
              <Sparkles size={17} />
              AI-ассистент
            </div>
            <textarea
              className="min-h-28 w-full resize-y rounded-md border border-zinc-300 p-3 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-100"
              value={assistantQuery}
              onChange={(event) => setAssistantQuery(event.target.value)}
              placeholder="Например: найди ИБП или сотрудника Иванова"
            />
            <button
              className="mt-3 inline-flex h-10 w-full items-center justify-center gap-2 rounded-md border border-zinc-300 bg-white px-4 text-sm font-medium hover:bg-zinc-100"
              type="button"
              onClick={askAssistant}
            >
              <FileSpreadsheet size={17} />
              Спросить
            </button>
            {assistantAnswer && (
              <pre className="mt-4 max-h-[400px] overflow-y-auto rounded-md border border-zinc-200 bg-zinc-50 p-3 whitespace-pre-wrap text-sm leading-6 text-zinc-700">
                {assistantAnswer}
              </pre>
            )}
          </aside>
        </div>
      </section>
    </main>
  )
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="*" element={<App />} />
      </Routes>
    </BrowserRouter>
  </React.StrictMode>,
)
