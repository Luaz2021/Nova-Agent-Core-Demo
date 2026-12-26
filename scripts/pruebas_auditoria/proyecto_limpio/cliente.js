// Codigo de navegador (limpio): la sesion va en cookies por @supabase/ssr; en localStorage solo preferencias
import { createBrowserClient } from '@supabase/ssr';

const supabase = createBrowserClient(import.meta.env.VITE_URL, import.meta.env.VITE_ANON);

export function guardarTema(tema) {
  localStorage.setItem('theme', tema);
  window.location.reload();
}
