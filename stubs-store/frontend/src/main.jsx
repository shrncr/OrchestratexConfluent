import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes, useLocation } from 'react-router-dom'
import { useEffect } from 'react'
import { StoreProvider } from './store'
import Layout from './components/Layout'
import Home from './pages/Home'
import Product from './pages/Product'
import Pricing from './pages/Pricing'
import Cart from './pages/Cart'
import Checkout from './pages/Checkout'
import Quote from './pages/Quote'
import OrderConfirmation from './pages/OrderConfirmation'
import Presenter from './pages/Presenter'
import NotFound from './pages/NotFound'
import './index.css'

function ScrollToTop() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])
  return null
}

// No <StrictMode>: in dev it runs effects twice, which would send duplicate view events.
createRoot(document.getElementById('root')).render(
  <BrowserRouter>
    <StoreProvider>
      <ScrollToTop />
      <Routes>
        <Route path="/presenter" element={<Presenter />} />
        <Route element={<Layout />}>
          <Route path="/" element={<Home />} />
          <Route path="/products/:id" element={<Product />} />
          <Route path="/pricing" element={<Pricing />} />
          <Route path="/cart" element={<Cart />} />
          <Route path="/checkout" element={<Checkout />} />
          <Route path="/quote" element={<Quote />} />
          <Route path="/orders/:orderId" element={<OrderConfirmation />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </StoreProvider>
  </BrowserRouter>,
)
