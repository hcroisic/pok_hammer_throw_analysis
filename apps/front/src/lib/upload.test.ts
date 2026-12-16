import { describe, expect, it } from 'vitest'
import { MAX_UPLOAD_BYTES, parseCaptureFps, uploadProblem } from './upload'

describe('parseCaptureFps (R8, relecture T11, B2)', () => {
  it('accepte un nombre décimal, avec point ou virgule', () => {
    expect(parseCaptureFps('240')).toBe(240)
    expect(parseCaptureFps(' 29,97 ')).toBe(29.97)
    expect(parseCaptureFps('119.88')).toBe(119.88)
  })

  it('refuse le reste : vide, nul, négatif, > 1000, notations exotiques', () => {
    for (const text of [
      '',
      '0',
      '-240',
      '1001',
      '0x10',
      '1e3',
      'abc',
      '240 i/s',
    ]) {
      expect(parseCaptureFps(text)).toBeNull()
    }
  })
})

describe('uploadProblem (R7, relecture T11, M1)', () => {
  it('refuse avant l’envoi un fichier de plus de 300 Mo ou d’un autre format', () => {
    expect(MAX_UPLOAD_BYTES).toBe(300 * 1024 * 1024)
    expect(uploadProblem({ name: 'a.mp4', size: MAX_UPLOAD_BYTES + 1 })).toBe(
      'Fichier trop lourd (au plus 300 Mo)',
    )
    expect(uploadProblem({ name: 'note.txt', size: 10 })).toBe(
      'Format non supporté (MP4 ou MOV)',
    )
  })

  it('accepte un MP4 ou un MOV dans la limite', () => {
    expect(uploadProblem({ name: 'Lancer.MOV', size: 1000 })).toBeNull()
    expect(uploadProblem({ name: 'a.mp4', size: MAX_UPLOAD_BYTES })).toBeNull()
  })
})
