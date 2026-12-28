export default {
  appName: "LifeOS",
  appTagline: "Personal Life Management System",
  loading: "Loading...",
  nav: {
    dashboard: "Dashboard",
    calendar: "Calendar & Planner",
    tasks: "Tasks",
    goals: "Goals",
    projects: "Projects",
    habits: "Habits",
    notes: "Notes",
    inbox: "Inbox",
    analytics: "Analytics",
    ai: "AI Assistant",
    settings: "Settings"
  },
  topbar: {
    menuToggle: "Menu",
    lock: "Lock",
    logout: "Log out",
    themeLight: "Light",
    themeDark: "Dark",
    switchLang: "فارسی"
  },
  auth: {
    setupTitle: "Set Up Your LifeOS Account",
    setupSubtitle: "Version 1 runs single-user and strictly local-first on your machine.",
    loginTitle: "Sign In to LifeOS",
    loginSubtitle: "Enter your credentials to access your personal workspace.",
    lockTitle: "Session Locked",
    lockSubtitle: "Enter your password to resume.",
    username: "Username",
    displayName: "Display name",
    password: "Password (minimum 8 characters)",
    currentPassword: "Current password",
    newPassword: "New password",
    createAccountBtn: "Create Account & Start",
    loginBtn: "Sign In",
    unlockBtn: "Unlock Session",
    logoutInstead: "Sign out"
  },
  dashboard: {
    welcome: "Welcome",
    systemOk: "Local Service Active",
    systemDegraded: "Check Needed",
    jalaliDate: "Jalali Date",
    gregorianDate: "Gregorian Date",
    localTime: "Tehran Time",
    versions: "App / Schema Version",
    sprintNoteTitle: "Development Phase (Sprint 2)",
    sprintNoteBody: "Argon2id authentication, session management, inactivity auto-lock, typed settings, bilingual RTL/LTR switching, and Light/Dark themes are active. Domain modules for tasks, calendar, goals, habits, and notes connect into this shell in subsequent sprints."
  },
  settings: {
    title: "Settings",
    saveBtn: "Save Settings",
    savedToast: "Settings saved successfully.",
    sections: {
      general: "General & Calendar",
      appearance: "Appearance & Theme",
      menu: "Main Navigation Order & Visibility",
      notifications: "Notifications & Reports",
      security: "Security, Password & Sessions"
    },
    fields: {
      language: "Interface Language",
      langFa: "Persian (RTL)",
      langEn: "English (LTR)",
      timezone: "Timezone",
      calendar: "Default Calendar",
      calJalali: "Jalali (Solar Hijri)",
      calGregorian: "Gregorian",
      weekStart: "Week Starts On",
      weekSat: "Saturday",
      weekSun: "Sunday",
      weekMon: "Monday",
      dateFormat: "Date Format",
      timeFormat: "Time Format",
      theme: "Theme",
      primaryColor: "Primary Accent Color",
      fontSize: "Font Size",
      fontSmall: "Small",
      fontMedium: "Medium",
      fontLarge: "Large",
      autoLockMinutes: "Inactivity Auto-Lock (minutes, 0 = disabled)",
      notifEnabled: "Enable notifications",
      notifSound: "Enable notification sound",
      weeklyReviewDay: "Weekly review day",
      dailyReport: "Daily report",
      weeklyReport: "Weekly report",
      monthlyReport: "Monthly report",
      dailyEnergyDefault: "Default daily energy level"
    },
    menuEditor: {
      moveUp: "Up",
      moveDown: "Down",
      visible: "Show",
      lockedVisible: "Always visible",
      saveMenuBtn: "Save Menu Layout",
      menuSavedToast: "Menu layout saved."
    },
    security: {
      changePasswordTitle: "Change Password",
      changePasswordBtn: "Update Password",
      passwordUpdatedToast: "Password updated successfully.",
      sessionsTitle: "Active Sessions",
      currentBadge: "Current",
      lockedBadge: "Locked",
      revokeBtn: "Revoke",
      revokedToast: "Session revoked."
    }
  },
  placeholder: {
    inDevelopment: "Scheduled for an Upcoming Sprint",
    description: "Database tables and navigation routing for this module are ready; full interactive functionality will be built in Sprints 3–10."
  }
};
