import { create } from 'zustand'
import * as api from '../lib/api'
import type { Brand, Look, Models } from '../lib/api'
import { attempt } from './ui'

interface LibraryState {
  looks: Look[]
  brands: Brand[]
  models: Models | null
  loadLooks: () => Promise<void>
  loadModels: () => Promise<void>
  choose: (model: string) => Promise<void>
}

export const useLibrary = create<LibraryState>((set, get) => ({
  looks: [],
  brands: [],
  models: null,
  loadLooks: async () => {
    if (get().looks.length) return
    const [looks, brands] = await Promise.all([attempt(api.library.looks()), attempt(api.library.brands())])
    set({ looks: looks ?? [], brands: brands ?? [] })
  },
  loadModels: async () => {
    const models = await attempt(api.settings.models())
    if (models) set({ models })
  },
  choose: async (model) => {
    const { models } = get()
    if (models) set({ models: { ...models, chosen: model } })
    await attempt(api.settings.set('model', model))
  },
}))
