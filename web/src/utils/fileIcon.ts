import {
  FileText, FileImage, FileVideo, FileAudio, FileSpreadsheet, FileCode, File,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

export function fileIcon(path: string): LucideIcon {
  const ext = path.split('.').pop()?.toLowerCase() ?? ''
  if (ext === 'md') return FileText
  if (['png', 'jpg', 'jpeg', 'gif', 'svg', 'webp', 'ico', 'bmp'].includes(ext)) return FileImage
  if (['mp4', 'mov', 'avi', 'mkv', 'webm'].includes(ext)) return FileVideo
  if (['mp3', 'wav', 'ogg', 'flac', 'm4a'].includes(ext)) return FileAudio
  if (['pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'odt', 'ods'].includes(ext)) return FileSpreadsheet
  if ([
    'js', 'ts', 'tsx', 'jsx', 'py', 'go', 'rs', 'cpp', 'c', 'h', 'hpp',
    'java', 'kt', 'swift', 'sh', 'bash', 'json', 'yaml', 'yml', 'toml',
    'xml', 'html', 'css', 'scss', 'sql', 'rb', 'php', 'lua',
  ].includes(ext)) return FileCode
  if (['txt', 'log', 'csv', 'ini', 'env', 'rst', 'tex'].includes(ext)) return FileText
  return File
}
