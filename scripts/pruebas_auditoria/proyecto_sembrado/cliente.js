// Codigo de navegador (sembrado)
import { createClient } from '@supabase/supabase-js';                       // supabase-navegador (informativo)

const supabase = createClient(import.meta.env.VITE_URL, import.meta.env.VITE_ANON);

export function guardarSesion(resp) {
  localStorage.setItem('access_token', resp.token);                          // token-storage
  window.location.reload();
}
