export const MAX_VIDEO_BYTES = 50 * 1024 * 1024;
export const MAX_VIDEO_SECONDS = 30;

export function fileError(file) {
  if (!/\.mp4$/i.test(file.name) && file.type !== 'video/mp4') return 'Choose an MP4 video.';
  if (file.size === 0) return 'This file is empty. Choose another video.';
  if (file.size > MAX_VIDEO_BYTES) return 'Choose a video no larger than 50 MB.';
  return '';
}

export function durationError(seconds) {
  return Number.isFinite(seconds) && seconds > MAX_VIDEO_SECONDS
    ? 'Choose a video that is 30 seconds or shorter.'
    : '';
}
