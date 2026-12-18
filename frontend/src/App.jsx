import { lazy, Suspense } from 'react'
import { Link, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout.jsx'
import { Skeleton } from './components/Premium.jsx'
import Home from './pages/Home.jsx'

const Analyst = lazy(() => import('./pages/Analyst.jsx'))
const Predictor = lazy(() => import('./pages/Predictor.jsx'))
const Records = lazy(() => import('./pages/Records.jsx'))
const Fantasy = lazy(() => import('./pages/Fantasy.jsx'))
const About = lazy(() => import('./pages/About.jsx'))
const Premium = lazy(() => import('./pages/Premium.jsx'))
const Settings = lazy(() => import('./pages/Settings.jsx'))
const Rankings = lazy(() => import('./pages/Rankings.jsx'))
const Players = lazy(() => import('./pages/Players.jsx'))
const PlayerDetail = lazy(() => import('./pages/PlayerDetail.jsx'))
const Roles = lazy(() => import('./pages/Roles.jsx'))
const Teams = lazy(() => import('./pages/Teams.jsx'))
const TeamDetail = lazy(() => import('./pages/TeamDetail.jsx'))
const Compare = lazy(() => import('./pages/Compare.jsx'))
const Matches = lazy(() => import('./pages/Matches.jsx'))
const MatchDetail = lazy(() => import('./pages/MatchDetail.jsx'))
const Upload = lazy(() => import('./pages/Upload.jsx'))
const VideoUpload = lazy(() => import('./pages/VideoUpload.jsx'))
const VideoDetails = lazy(() => import('./pages/VideoDetails.jsx'))
const ProjectProgress = lazy(() => import('./pages/ProjectProgress.jsx'))

function NotFound() {
  return (
    <div className="glass-card" style={{ maxWidth: 520, margin: '40px auto', textAlign: 'center' }}>
      <h2>Page not found</h2>
      <p className="muted">That AiCric route does not exist.</p>
      <Link className="gradient-button" to="/">Back to Dashboard</Link>
    </div>
  )
}

function LazyPage({ children }) {
  return (
    <Suspense fallback={<Skeleton rows={5} />}>
      {children}
    </Suspense>
  )
}

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="analyst" element={<LazyPage><Analyst /></LazyPage>} />
        <Route path="predictor" element={<LazyPage><Predictor /></LazyPage>} />
        <Route path="records" element={<LazyPage><Records /></LazyPage>} />
        <Route path="fantasy" element={<LazyPage><Fantasy /></LazyPage>} />
        <Route path="about" element={<LazyPage><About /></LazyPage>} />
        <Route path="premium" element={<LazyPage><Premium /></LazyPage>} />
        <Route path="settings" element={<LazyPage><Settings /></LazyPage>} />
        <Route path="rankings" element={<LazyPage><Rankings /></LazyPage>} />
        <Route path="players" element={<LazyPage><Players /></LazyPage>} />
        <Route path="players/:id" element={<LazyPage><PlayerDetail /></LazyPage>} />
        <Route path="roles" element={<LazyPage><Roles /></LazyPage>} />
        <Route path="teams" element={<LazyPage><Teams /></LazyPage>} />
        <Route path="teams/:id" element={<LazyPage><TeamDetail /></LazyPage>} />
        <Route path="compare" element={<LazyPage><Compare /></LazyPage>} />
        <Route path="matches" element={<LazyPage><Matches /></LazyPage>} />
        <Route path="matches/:id" element={<LazyPage><MatchDetail /></LazyPage>} />
        <Route path="upload" element={<LazyPage><Upload /></LazyPage>} />
        <Route path="videos" element={<LazyPage><VideoUpload /></LazyPage>} />
        <Route path="videos/:id" element={<LazyPage><VideoDetails /></LazyPage>} />
        <Route path="progress" element={<LazyPage><ProjectProgress /></LazyPage>} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
