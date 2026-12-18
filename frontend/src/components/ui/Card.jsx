import { motion } from 'motion/react';

// Resolve motion components once: creating them during render would give React a new
// component type each time and remount the card (losing form state such as chosen files).
const TAGS = { section: motion.section, div: motion.div, li: motion.li, article: motion.article };

export function Card({ as = 'section', className = '', children, hover = false, ...props }) {
  const Tag = TAGS[as] ?? TAGS.section;
  return (
    <Tag
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
      whileHover={hover ? { y: -2, boxShadow: 'var(--shadow-lift)' } : undefined}
      className={`card ${className}`}
      {...props}
    >
      {children}
    </Tag>
  );
}

export function CardHeader({ title, description = null, icon: Icon = null, actions = null }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-slate-100 px-5 py-4">
      <div className="flex items-start gap-3">
        {Icon && (
          <span className="mt-0.5 grid h-8 w-8 place-items-center rounded-lg bg-brand-50 text-brand-700">
            <Icon className="h-4 w-4" aria-hidden="true" />
          </span>
        )}
        <div>
          <h2 className="font-semibold text-slate-900">{title}</h2>
          {description && <p className="mt-0.5 text-sm text-slate-500">{description}</p>}
        </div>
      </div>
      {actions}
    </div>
  );
}
