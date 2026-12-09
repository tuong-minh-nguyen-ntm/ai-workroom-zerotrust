/* AI Workroom — Pacing Configuration (Reduced by 1s per act/step) */
(function (global) {
  "use strict";

  const STAGE_TIMING = {
    timeScale: 1.0,
    act1: {
      pipelineHoldMs: 800,
      postReadHoldMs: 1200,
      hallucinationHoldMs: 2400,
    },
    act2: {
      xrayMs: 2500,
      pipelineHoldMs: 1400,
      ownerReadMs: 900,
      denyHoldMs: 1800,
      postHoldMs: 1400,
    },
    act3: {
      step1Ms: 1000,
      faceIdMs: 1000,
      verifyHoldMs: 1800,
      postHoldMs: 1200,
    },
    act4: {
      phase4AMs: 3200,
      phase4BMs: 3200,
      postHoldMs: 1000,
    },
    act5: {
      xrayMs: 2500,
      pipelineHoldMs: 1500,
      ownerAlertMs: 800,
      panicPressMs: 1000,
      panicLockHoldMs: 2400,
    },
  };

  global.WORKROOM_STAGE_CONFIG = { STAGE_TIMING };
})(window);
