import { ApiError } from '@/lib/http'

export type ChatErrorKind =
  | 'network'
  | 'auth'
  | 'grounding'
  | 'retrieval'
  | 'generic'

export type ClassifiedChatError = {
  kind: ChatErrorKind
  title: string
  message: string
  showLoginLink: boolean
}

function messageIncludesAny(text: string, needles: string[]): boolean {
  const lower = text.toLowerCase()
  return needles.some((needle) => lower.includes(needle.toLowerCase()))
}

function looksLikeValidationPayload(text: string): boolean {
  return messageIncludesAny(text, [
    'union_tag_invalid',
    '"detail"',
    'unprocessable',
    'expected_tags',
  ])
}

export function classifyChatError(error: Error): ClassifiedChatError {
  if (error instanceof ApiError) {
    if (error.isNetworkError) {
      return {
        kind: 'network',
        title: 'Bağlantı sorunu',
        message:
          'Sunucuya ulaşılamıyor. Bağlantınızı ve arka uç servisinin çalıştığını kontrol edin.',
        showLoginLink: false,
      }
    }

    if (error.status === 401) {
      return {
        kind: 'auth',
        title: 'Oturum süresi doldu',
        message: 'Oturumunuzun süresi doldu. Lütfen yeniden giriş yapın.',
        showLoginLink: true,
      }
    }

    if (error.status === 403) {
      return {
        kind: 'auth',
        title: 'Erişim reddedildi',
        message: 'Bu sohbete erişim yetkiniz yok.',
        showLoginLink: false,
      }
    }

    if (error.status === 422) {
      return {
        kind: 'generic',
        title: 'İstek geçersiz',
        message: 'Mesaj gönderilemedi. Sayfayı yenileyip tekrar deneyin.',
        showLoginLink: false,
      }
    }
  }

  const text = error.message || ''

  if (looksLikeValidationPayload(text)) {
    return {
      kind: 'generic',
      title: 'İstek geçersiz',
      message: 'Mesaj gönderilemedi. Sayfayı yenileyip tekrar deneyin.',
      showLoginLink: false,
    }
  }

  if (
    messageIncludesAny(text, [
      'grounding',
      'verified against source',
      'source passages',
      'fully verify',
      'doğrulanamadı',
      'kaynak pasaj',
    ])
  ) {
    return {
      kind: 'grounding',
      title: 'Yanıt doğrulanamadı',
      message:
        text ||
        'Yanıt kaynak belgelere göre doğrulanamadı. Soruyu yeniden ifade etmeyi deneyin.',
      showLoginLink: false,
    }
  }

  if (
    messageIncludesAny(text, [
      'assistant run failed',
      'asistan çalışması',
      'retrieval',
    ])
  ) {
    return {
      kind: 'retrieval',
      title: 'Arama başarısız',
      message:
        text || 'Arama veya analiz başarısız oldu. Lütfen tekrar deneyin.',
      showLoginLink: false,
    }
  }

  if (messageIncludesAny(text, ['failed to fetch', 'network', 'cors'])) {
    return {
      kind: 'network',
      title: 'Bağlantı sorunu',
      message:
        'Sunucuya ulaşılamıyor. Bağlantınızı ve arka uç servisinin çalıştığını kontrol edin.',
      showLoginLink: false,
    }
  }

  return {
    kind: 'generic',
    title: 'Bir şeyler ters gitti',
    message: text || 'Mesajınız gönderilirken bir hata oluştu.',
    showLoginLink: false,
  }
}
