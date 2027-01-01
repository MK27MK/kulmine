import type { EngineInterface, RenderInput } from 'claude-code'

import type { ProjectSetting } from '../../types'
import { runKulmine } from './run_kulmine'

// The project's choices in kulmine's row above the prompt (`show_row.tsx`): who takes the manual steps, and where the agent commits
// its work. The agent hears a new choice with the user's next message, from `hooks/guides/inject_guides.py`.

async function chooseOption($: EngineInterface, setting: ProjectSetting, option: string, refreshRow: () => Promise<void>) {
  if (option === setting.option) return
  if (!(await runKulmine($, ['settings', setting.key, option]))) {
    // The menu shows the user's pick until it is drawn again, also when it could not be saved.
    $.ui.invalidate('ui.render')
    return
  }
  const label = setting.options.find(({ value }) => value === option)?.label
  $.ui.toast(`${setting.name}: ${label}, from your next message`)
  await refreshRow()
}

export function drawSettings(
  $: EngineInterface,
  renderEvent: RenderInput<'AbovePrompt'>,
  projectSettings: ProjectSetting[],
  refreshRow: () => Promise<void>,
) {
  const { Select } = $.ui.resolve(renderEvent)
  return projectSettings.map(setting => (
    <Select
      key={setting.key}
      label={setting.name}
      value={setting.option}
      options={setting.options}
      onSelect={option => void chooseOption($, setting, option, refreshRow)}
    />
  ))
}
