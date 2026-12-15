/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** URL de base de l'API (défaut : http://localhost:8000). */
  readonly VITE_API_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
