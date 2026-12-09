<?php

namespace Kanboard\Plugin\NegatedFilters;

use Kanboard\Core\Plugin\Base;
use Kanboard\Core\Translator;
use Kanboard\Filter\TaskAssigneeFilter;
use Kanboard\Filter\TaskCategoryFilter;
use Kanboard\Filter\TaskColumnFilter;
use Kanboard\Filter\TaskSwimlaneFilter;
use Kanboard\Filter\TaskTagFilter;
use Kanboard\Plugin\NegatedFilters\Filter\NegatedFilter;

/**
 * Negated search filters: not_column:, not_assignee:, not_category:, not_tag:, not_swimlane:,
 * and not_allassignees: if the Group_assign plugin is installed.
 * They work wherever the task search does: board and list filter, search page, API searchTasks.
 */
class Plugin extends Base
{
    public function initialize()
    {
        // taskLexer is a factory: this runs for every search, with the current user.
        $this->container->extend('taskLexer', function ($taskLexer, $c) {
            $baseQueryFactory = function () use ($c) {
                return $c['taskFinderModel']->getExtendedQuery();
            };

            // The core filters are set up as in Kanboard's FilterProvider.
            $positiveFilters = array(
                'not_column'   => new TaskColumnFilter(),
                'not_assignee' => TaskAssigneeFilter::getInstance()->setCurrentUserId($c['userSession']->getId()),
                'not_category' => new TaskCategoryFilter(),
                'not_tag'      => TaskTagFilter::getInstance()->setDatabase($c['db']),
                'not_swimlane' => new TaskSwimlaneFilter(),
            );

            // Group_assign's allassignees: (main assignee, other assignees, assigned group),
            // set up as in its Plugin.php.
            $allAssigneeFilter = '\Kanboard\Plugin\Group_assign\Filter\TaskAllAssigneeFilter';
            if (class_exists($allAssigneeFilter)) {
                $positiveFilters['not_allassignees'] = $allAssigneeFilter::getInstance()
                    ->setDatabase($c['db'])
                    ->setCurrentUserId($c['userSession']->getId());
            }

            foreach ($positiveFilters as $attribute => $positiveFilter) {
                $taskLexer->withFilter(NegatedFilter::getInstance()
                    ->setAttribute($attribute)
                    ->setPositiveFilter($positiveFilter)
                    ->setBaseQueryFactory($baseQueryFactory));
            }

            return $taskLexer;
        });
    }

    public function onStartup()
    {
        Translator::load($this->languageModel->getCurrentLanguage(), __DIR__.'/Locale');
    }

    public function getPluginName()
    {
        return 'NegatedFilters';
    }

    public function getPluginDescription()
    {
        return t('Negated search filters: not_column:, not_assignee:, not_category:, not_tag:, not_swimlane:, not_allassignees: (with Group_assign).');
    }

    public function getPluginAuthor()
    {
        return 'Laszlo Nagy';
    }

    public function getPluginVersion()
    {
        return '1.0.0';
    }

    public function getCompatibleVersion()
    {
        return '>=1.2.20';
    }

    public function getPluginHomepage()
    {
        return 'https://github.com/nagylzs/NegatedFilters';
    }
}
