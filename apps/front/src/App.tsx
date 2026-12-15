/** Routes (cadrage §7.4). */
import { Container } from '@chakra-ui/react'
import { Route, Routes } from 'react-router'
import { AnalysisPage } from './pages/AnalysisPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { UploadPage } from './pages/UploadPage'

export default function App() {
  return (
    <Container maxW="6xl" py="8">
      <Routes>
        <Route path="/" element={<UploadPage />} />
        <Route path="/analyses/:id" element={<AnalysisPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </Container>
  )
}
