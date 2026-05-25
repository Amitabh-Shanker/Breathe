import { Routes, Route, NavLink, useLocation } from 'react-router-dom'
import Dashboard from './pages/Dashboard'
import Upload from './pages/Upload'
import Review from './pages/Review'

const NAV = [
  { to: '/',        label: 'Dashboard' },
  { to: '/upload',  label: 'Upload Data' },
  { to: '/review',  label: 'Review' },
]

export default function App() {
  return (
    <div className="min-h-screen flex flex-col">
      <header className="bg-breathe-green text-white shadow-md">
        <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
          <div>
            <span className="text-xl font-bold tracking-tight">Breathe ESG</span>
            <span className="ml-3 text-breathe-light text-sm opacity-80">Emissions Review</span>
          </div>
          <nav className="flex gap-2">
            {NAV.map(({ to, label }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  `px-4 py-2 rounded text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-white text-breathe-green'
                      : 'text-white hover:bg-white/20'
                  }`
                }
              >
                {label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>

      <main className="flex-1 max-w-7xl mx-auto w-full px-6 py-8">
        <Routes>
          <Route path="/"        element={<Dashboard />} />
          <Route path="/upload"  element={<Upload />} />
          <Route path="/review"  element={<Review />} />
        </Routes>
      </main>

      <footer className="text-center text-xs text-gray-400 py-4 border-t">
        Breathe ESG — Internal analyst tool. Records approved here are locked for audit.
      </footer>
    </div>
  )
}
