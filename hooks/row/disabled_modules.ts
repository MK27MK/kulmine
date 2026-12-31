import { atom, read, update } from 'claude-code'
import type { EngineInterface } from 'claude-code'

import type { ModuleFile } from '../../types'

// The interface modules the project disabled on the web app's Architecture screen. `row_state.py` names them each time the row
// refreshes, so a choice reaches an open session within that time, and what a module draws is drawn again.
const disabledModules = atom({ plugin: 'kulmine', key: 'disabledModules' } as const, [] as ModuleFile[])

export async function isModuleDisabled($: EngineInterface, file: ModuleFile): Promise<boolean> {
  return (await read($, disabledModules)).includes(file)
}

export async function takeDisabledModules($: EngineInterface, files: ModuleFile[]) {
  if (JSON.stringify(files) === JSON.stringify(await read($, disabledModules))) return
  await update($, disabledModules, () => files).catch(() => undefined)
}
