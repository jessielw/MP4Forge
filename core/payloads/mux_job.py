from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

from core.enums.job_status import JobStatus
from core.job_states import AudioState, ChapterState, SubtitleState, VideoState


class InvalidMuxJob(ValueError):
    """A job cannot be queued with the selected inputs and output."""


@dataclass
class MuxJob:
    """Represents a single muxing job with full metadata"""

    job_id: UUID = field(default_factory=uuid4)
    video: VideoState | None = None
    audio_tracks: list[AudioState] = field(default_factory=list)
    subtitle_tracks: list[SubtitleState] = field(default_factory=list)
    chapters: ChapterState | None = None
    output_file: Path = Path("output.mp4")
    status: JobStatus = JobStatus.QUEUED
    progress: float = 0.0
    error_message: str | None = None
    created_at: datetime = field(default_factory=datetime.now)
    started_at: datetime | None = None
    completed_at: datetime | None = None

    def validate(self) -> None:
        """Check the selected media and output before starting a job."""
        if self.video is None and not self.audio_tracks:
            raise InvalidMuxJob("Add a video file or at least one audio track.")

        is_m4a = self.output_file.suffix.lower() == ".m4a"
        if self.video is None and not is_m4a:
            raise InvalidMuxJob("Choose an .m4a output file for an audio-only job.")
        if is_m4a and (self.video or self.subtitle_tracks):
            raise InvalidMuxJob("Remove video and subtitle tracks to save as .m4a.")

        input_paths = [
            track.input_file for track in [*self.audio_tracks, *self.subtitle_tracks]
        ]
        if self.video:
            input_paths.append(self.video.input_file)
        output_path = self.output_file.resolve()
        for input_path in input_paths:
            try:
                same_file = input_path.resolve() == output_path or input_path.samefile(
                    output_path
                )
            except FileNotFoundError:
                continue
            if same_file:
                raise InvalidMuxJob(
                    "Choose an output file different from the input files."
                )

    def to_dict(self) -> dict:
        """Export job as dictionary for serialization"""
        return {
            "job_id": str(self.job_id),
            "video": self.video.to_dict() if self.video else None,
            "audio_tracks": [track.to_dict() for track in self.audio_tracks],
            "subtitle_tracks": [track.to_dict() for track in self.subtitle_tracks],
            "chapters": self.chapters.to_dict() if self.chapters else None,
            "output_file": str(self.output_file),
            "status": self.status.name,
            "progress": self.progress,
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat()
            if self.completed_at
            else None,
        }
