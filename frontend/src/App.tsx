import React from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { AppLayout } from './components/layout/AppLayout';
import { DashboardPage } from './pages/DashboardPage';
import { ResumeStudioPage } from './pages/ResumeStudioPage';
import { JobMatcherPage } from './pages/JobMatcherPage';
import { SkillGapPage } from './pages/SkillGapPage';
import { InterviewPrepPage } from './pages/InterviewPrepPage';
import { RoadmapPage } from './pages/RoadmapPage';
import { RagAssistantPage } from './pages/RagAssistantPage';
import { CompanyIntelPage } from './pages/CompanyIntelPage';

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<AppLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="resumes" element={<ResumeStudioPage />} />
          <Route path="jobs" element={<JobMatcherPage />} />
          <Route path="skills" element={<SkillGapPage />} />
          <Route path="interview" element={<InterviewPrepPage />} />
          <Route path="roadmap" element={<RoadmapPage />} />
          <Route path="rag" element={<RagAssistantPage />} />
          <Route path="companies" element={<CompanyIntelPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
};

export default App;
