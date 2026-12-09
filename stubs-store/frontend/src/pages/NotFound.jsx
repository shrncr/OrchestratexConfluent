import { Link } from 'react-router-dom'
import { useViewEvent } from '../store'
import { track } from '../api'

export default function NotFound({ trackView = true }) {
  useViewEvent((page) => track('page_viewed', page), trackView)
  return (
    <div className="page pt-12">
      <h1 className="text-2xl">Page not found</h1>
      <p className="mt-3 text-ink-soft">
        The product may no longer be listed. <Link to="/" className="link text-ink">Go to the catalog</Link>.
      </p>
    </div>
  )
}
