<script lang="ts">
  import FileInput from "./FileInput.svelte";
  import LanguageSelect from "./LanguageSelect.svelte";
  import MultiTrackWidget from "./MultiTrackWidget.svelte";
  import { ApiClient } from "$lib/api";
  import {
    audioTracks,
    setDefaultAudioTrack,
    type AudioTrack,
  } from "$lib/stores/tracks";
  import { audioPresetTitles } from "$lib/stores/settings";
  import { currentTab } from "$lib/stores/navigation";
  import { toast } from "$lib/stores/toast";

  const audioExtensions = [
    ".aac",
    ".ac3",
    ".ac4",
    ".adts",
    ".aif",
    ".aiff",
    ".dts",
    ".eac3",
    ".ec3",
    ".flac",
    ".m4a",
    ".mp2",
    ".mp3",
    ".mp4",
    ".ogg",
    ".opus",
    ".thd",
    ".truehd",
    ".wav",
  ];

  let activeTrackId = $state("");
  let contextMenuVisible = $state(false);
  let contextMenuX = $state(0);
  let contextMenuY = $state(0);

  // use store directly - no local copy to avoid loops
  const tracks = $derived($audioTracks);

  // set initial active track when tracks are added
  $effect(() => {
    if (tracks.length > 0 && !activeTrackId) {
      activeTrackId = tracks[0].id;
    }
  });

  const activeTrack = $derived(tracks.find((t) => t.id === activeTrackId));

  let tabs = $derived(
    tracks.map((track, idx) => ({
      id: track.id,
      label: `Track ${idx + 1}`,
    }))
  );

  // properties to display in MediaInfo table for audio
  const audioDisplayProperties: Record<string, string> = {
    format: "Format",
    format_profile: "Profile",
    codec_id: "Codec ID",
    other_duration: "Duration",
    other_bit_rate: "Bit Rate",
    channel_s: "Channels",
    sampling_rate: "Sample Rate",
    bit_depth: "Bit Depth",
    compression_mode: "Compression Mode",
  };

  // compute mediaInfoRows directly from mediaInfoData
  const mediaInfoRows = $derived.by(() => {
    const data = activeTrack?.mediaInfoData;
    if (!data) return [];

    const rows: Array<{ property: string; value: string }> = [];

    for (const [key, displayName] of Object.entries(audioDisplayProperties)) {
      const value = data[key];

      if (value !== null && value !== undefined) {
        let displayValue = String(value);

        if (key === "other_duration" && Array.isArray(value)) {
          displayValue = value[0] || "";
        } else if (key === "other_bit_rate" && Array.isArray(value)) {
          displayValue = value[0] || "";
        }

        rows.push({
          property: displayName,
          value: displayValue,
        });
      }
    }

    if (data.format === "AC-4") {
      for (const [key, value] of Object.entries(data)) {
        const presentation = /^presentation_(\d+)$/.exec(key);
        if (presentation && typeof value === "string" && value) {
          rows.push({ property: `Presentation ${presentation[1]}`, value });
        }
      }
    }

    return rows;
  });

  function addTrack() {
    const newTrack: AudioTrack = {
      id: `audio-${Date.now()}`,
      filePath: "",
      language: "",
      title: "",
      delay: 0,
      isDefault: false,
    };

    audioTracks.update((t) => [...t, newTrack]);
    activeTrackId = newTrack.id;
  }

  function removeTrack(id: string) {
    audioTracks.update((t) => {
      const filtered = t.filter((track) => track.id !== id);
      // if removed track was default, make first track default
      if (filtered.length > 0 && !filtered.some((t) => t.isDefault)) {
        filtered[0].isDefault = true;
      }
      return filtered;
    });

    if (activeTrackId === id && $audioTracks.length > 0) {
      activeTrackId = $audioTracks[0].id;
    }
  }

  function reorderTracks(newTabs: Array<{ id: string; label: string }>) {
    // create a map of current tracks by id for fast lookup
    const trackMap = new Map(tracks.map((t) => [t.id, t]));

    // reorder tracks based on new tab order
    const reordered = newTabs
      .map((tab) => trackMap.get(tab.id))
      .filter(Boolean) as AudioTrack[];

    audioTracks.set(reordered);
  }

  function updateTrack(updates: Partial<AudioTrack>) {
    if (!activeTrack) return;

    audioTracks.update((t) =>
      t.map((track) =>
        track.id === activeTrackId ? { ...track, ...updates } : track
      )
    );
  }

  function updateTrackLanguage(lang: string) {
    updateTrack({ language: lang });
  }

  function handleDefaultChange(checked: boolean) {
    if (checked && activeTrack) {
      setDefaultAudioTrack(activeTrack.id);
    }
  }

  function showContextMenu(e: MouseEvent) {
    e.preventDefault();
    contextMenuX = e.clientX;
    contextMenuY = e.clientY;
    contextMenuVisible = true;
  }

  function hideContextMenu() {
    contextMenuVisible = false;
  }

  function addTitleToPresets() {
    if (!activeTrack?.title.trim()) return;

    const title = activeTrack.title.trim();
    if ($audioPresetTitles.includes(title)) {
      toast.warning(`Title "${title}" already exists in presets.`);
      return;
    }

    audioPresetTitles.update((presets) => [...presets, title]);
    toast.success(`Added "${title}" to presets`);
    hideContextMenu();
  }

  function removeTitleFromPresets() {
    if (!activeTrack?.title.trim()) return;

    const title = activeTrack.title.trim();
    audioPresetTitles.update((presets) => presets.filter((p) => p !== title));
    toast.info(`Removed "${title}" from presets`);
    hideContextMenu();
  }

  function managePresets() {
    currentTab.set("settings");
    hideContextMenu();
  }

  const isTitleInPresets = $derived(
    activeTrack?.title.trim()
      ? $audioPresetTitles.includes(activeTrack.title.trim())
      : false
  );

  const hasTitleValue = $derived(!!activeTrack?.title.trim());

  // close context menu on click outside
  $effect(() => {
    if (contextMenuVisible) {
      const handleClick = () => hideContextMenu();
      document.addEventListener("click", handleClick);
      return () => document.removeEventListener("click", handleClick);
    }
  });

  async function handleFileSelect(filePath: string) {
    const selectedTrack = activeTrack;
    if (!selectedTrack) return;
    if (selectedTrack.filePath === filePath && selectedTrack.mediaInfoData) return;

    updateTrack({
      filePath,
      trackId: undefined,
      mediaInfo: undefined,
      mediaInfoData: undefined,
    });
    try {
      const { mediainfo } = await ApiClient.getMediaInfo(filePath);
      const audioTrackData = JSON.parse(mediainfo).tracks?.find(
        (track: any) => track.track_type === "Audio"
      );
      if (!audioTrackData) return;

      audioTracks.update((tracks) =>
        tracks.map((track) => {
          if (track.id !== selectedTrack.id || track.filePath !== filePath) {
            return track;
          }
          return {
            ...track,
            mediaInfo: mediainfo,
            mediaInfoData: audioTrackData,
            language: audioTrackData.language?.toLowerCase() || track.language,
            title: audioTrackData.title || track.title,
          };
        })
      );
    } catch (e) {
      console.error("Failed to load MediaInfo:", e);
    }
  }

  function isAudioFile(fileName: string): boolean {
    const normalizedName = fileName.toLowerCase();
    return audioExtensions.some((extension) => normalizedName.endsWith(extension));
  }
</script>

<div class="tab-container">
  <h2>Audio Tracks</h2>

  {#if tracks.length === 0}
    <div class="empty-state">
      <p>No audio tracks added</p>
      <button class="add-button" onclick={addTrack}>+ Add Audio Track</button>
    </div>
  {:else}
    <MultiTrackWidget
      {tabs}
      bind:activeTabId={activeTrackId}
      onAddTrack={addTrack}
      onRemoveTrack={removeTrack}
      onReorderTabs={reorderTracks}
    >
      {#if activeTrack}
        <div class="track-form">
          <div class="form-group">
            <FileInput
              value={activeTrack.filePath}
              onFileSelect={handleFileSelect}
              fileFilter={isAudioFile}
              label="Audio File"
              id="audio-file-path"
            />
          </div>

          <div class="form-group">
            <LanguageSelect
              bind:value={activeTrack.language}
              id="audio-language"
              label="Language"
            />
          </div>

          <div class="form-group">
            <label for="audio-title">Title</label>
            <input
              id="audio-title"
              type="text"
              value={activeTrack.title}
              oninput={(e) => updateTrack({ title: e.currentTarget.value })}
              oncontextmenu={showContextMenu}
              placeholder="Enter title..."
            />
          </div>

          <div class="form-group">
            <label for="audio-delay">Delay (ms)</label>
            <input
              id="audio-delay"
              type="number"
              value={activeTrack.delay}
              oninput={(e) =>
                updateTrack({ delay: Number(e.currentTarget.value) })}
            />
          </div>

          <div class="form-group">
            <label class="checkbox-label">
              <input
                type="checkbox"
                checked={activeTrack.isDefault}
                onchange={(e) => handleDefaultChange(e.currentTarget.checked)}
              />
              Default
            </label>
          </div>

          {#if mediaInfoRows.length > 0}
            <div class="form-group">
              <div class="section-label">MediaInfo</div>
              <div class="mediainfo-table">
                <table>
                  <thead>
                    <tr>
                      <th>Property</th>
                      <th>Value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {#each mediaInfoRows as row}
                      <tr>
                        <td>{row.property}</td>
                        <td>{row.value}</td>
                      </tr>
                    {/each}
                  </tbody>
                </table>
              </div>
            </div>
          {/if}
        </div>
      {/if}
    </MultiTrackWidget>
  {/if}
</div>

{#if contextMenuVisible}
  <div
    class="preset-context-menu"
    style="left: {contextMenuX}px; top: {contextMenuY}px;"
  >
    {#if hasTitleValue}
      {#if isTitleInPresets}
        <button
          class="preset-context-menu-item"
          onclick={removeTitleFromPresets}
        >
          Remove from Presets
        </button>
      {:else}
        <button class="preset-context-menu-item" onclick={addTitleToPresets}>
          Save to Presets
        </button>
      {/if}
      <hr />
    {/if}
    <button class="preset-context-menu-item" onclick={managePresets}>
      Manage Presets...
    </button>
  </div>
{/if}

<style>
  .tab-container {
    max-width: 900px;
    margin: 0 auto;
  }

  h2 {
    margin-bottom: 1.5rem;
    color: var(--text-primary);
  }

  .empty-state {
    margin-top: 2rem;
    padding: 3rem 2rem;
    text-align: center;
    border: 2px dashed var(--border-color);
    border-radius: 8px;
  }

  .empty-state p {
    color: var(--text-secondary);
    margin-bottom: 1rem;
  }

  .add-button {
    padding: 0.75rem 1.5rem;
    background: #0066cc;
    color: white;
    border: none;
    border-radius: 4px;
    font-weight: 500;
    cursor: pointer;
    transition: background 0.2s;
  }

  .add-button:hover {
    background: #0052a3;
  }

  .track-form {
    display: flex;
    flex-direction: column;
    gap: 1rem;
  }

  .form-group {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }

  label {
    font-weight: 500;
    color: var(--text-primary);
  }

  input[type="text"],
  input[type="number"] {
    width: 100%;
    padding: 0.5rem;
    border: 1px solid var(--border-color);
    border-radius: 4px;
    background: var(--bg-primary);
    color: var(--text-primary);
  }

  .checkbox-label {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    cursor: pointer;
  }

  .checkbox-label input[type="checkbox"] {
    width: 18px;
    height: 18px;
    cursor: pointer;
  }

  .section-label {
    font-weight: 600;
    color: var(--text-primary);
    margin-top: 0.5rem;
  }

  .mediainfo-table {
    max-height: 300px;
    border: 1px solid var(--border-color);
    border-radius: 4px;
    overflow: auto;
  }

  table {
    width: 100%;
    border-collapse: collapse;
  }

  thead {
    background: var(--bg-secondary);
    position: sticky;
    top: 0;
  }

  th {
    text-align: left;
    padding: 0.75rem;
    font-weight: 600;
    color: var(--text-primary);
    border-bottom: 1px solid var(--border-color);
  }

  td {
    padding: 0.75rem;
    color: var(--text-primary);
    border-bottom: 1px solid var(--border-color);
  }

  tbody tr:last-child td {
    border-bottom: none;
  }

  tbody tr:nth-child(even) {
    background: var(--bg-secondary);
  }

  tbody tr:hover {
    background: var(--bg-hover);
  }
</style>
