import React from 'react'
// import 'antd/dist/antd.css'
import './index.less'
import { BrowserRouter as Router, Route, Routes } from 'react-router-dom'
import MedCheck from './pages/MedCheck'
import './v2/v2.less'
import { Home, CaseDemo } from './v2/Pages'
import StudyRunner from './v2/study/StudyRunner'

export default function () {
  return (
    <div className="app">
      <Router>
        <Routes>
          <Route path="/" element={<Home />}></Route>
          <Route path="/study/:pid" element={<StudyRunner />}></Route>
          <Route path="/medcheck/:key" element={<CaseDemo mode="medcheck" />}></Route>
          <Route path="/baseline/:key" element={<CaseDemo mode="baseline" />}></Route>
          <Route path="/legacy" element={<MedCheck />}></Route>
        </Routes>
      </Router>
    </div>
  )
}
