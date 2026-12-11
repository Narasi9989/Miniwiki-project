export const ROLES = Object.freeze({ ADMIN: 'ADMIN', EDITOR: 'EDITOR', VIEWER: 'VIEWER' });

export const CONTRIBUTOR_ROLES = [ROLES.ADMIN, ROLES.EDITOR];
export const ADMIN_ROLES = [ROLES.ADMIN];

export const ARTICLE_STATUSES = ['DRAFT', 'IN_REVIEW', 'PUBLISHED', 'NEEDS_UPDATE', 'ARCHIVED'];

const isContributor = (role) => CONTRIBUTOR_ROLES.includes(role);
const isAdmin = (role) => role === ROLES.ADMIN;

export const permissions = {
  manageCategories: isAdmin,
  manageUsers: isAdmin,
  createArticle: isContributor,
  editArticle: (role, article) => isContributor(role) && (article?.status !== 'ARCHIVED' || isAdmin(role)),
  publishArticle: isContributor,
  archiveArticle: isAdmin,
  deleteArticle: isAdmin,
  viewVersions: isContributor,
  seeAllStatuses: isContributor,
  useAIEditorTools: isContributor,
  allowedStatuses: (role) => (isAdmin(role) ? ARTICLE_STATUSES : ['DRAFT', 'IN_REVIEW', 'PUBLISHED', 'NEEDS_UPDATE']),
};
