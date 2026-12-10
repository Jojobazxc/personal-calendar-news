import { Button } from './Button'

export function ErrorNotice({ message, retry }: { message: string; retry?: () => void }) {
  return <div className="error-notice" role="alert"><p>{message}</p>
    {retry && <Button className="button-secondary" onClick={retry}>Повторить</Button>}
  </div>
}
